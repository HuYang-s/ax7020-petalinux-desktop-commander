// SPDX-License-Identifier: GPL-2.0
/* Bounded AX7020 AXI-DMA loopback diagnostic, no user-supplied DMA address. */
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/dmaengine.h>
#include <linux/dma-mapping.h>
#include <linux/completion.h>
#include <linux/mutex.h>
#include <linux/ktime.h>
#include <linux/slab.h>
#include <linux/jiffies.h>
#include <linux/io.h>
#include <linux/sysfs.h>
#include <linux/of_address.h>
#include <linux/iopoll.h>
#include <linux/workqueue.h>
#include <linux/wait.h>
#include <linux/vmalloc.h>
#include <linux/sched/signal.h>
#include <linux/delay.h>
#define MAX_BYTES (1024*1024)
struct ctx {
 struct dma_chan *tx,*rx;
 struct device *txdev,*rxdev;
 struct mutex lock,guard_lock;
 pid_t guard_owner;
 bool guard_beat;
 struct completion txdone,rxdone;
 void *txbuf,*rxbuf;
 dma_addr_t txdma,rxdma;
 bool poisoned;
 void __iomem *cap_regs,*safety_regs,*dma_regs;
 void *ringbuf,*ringcopy;
 bool cap_is_ring,ring_beat;
 unsigned long ring_deadline;
 dma_addr_t ringdma;
 dma_cookie_t ring_cookie;
 bool ring_active;
 unsigned int ring_interval,ring_consumed;
 atomic_t ring_callbacks;
 wait_queue_head_t ring_wait;
 struct delayed_work ring_expiry;
 u64 ring_t0;
 size_t cap_bytes;
 char report[256];
};
static bool dma_halted(struct ctx *c);
/* AXI DMA resets both channels; the 6.1.5 vendor driver only reenables
 * the reset channel's IRQ mask. Both DMAengine channels are exclusively
 * owned by this client. Restore ONLY IRQ-enable bits while both are idle,
 * before descriptor submission; never modify addresses, RS or reset. */
static bool dma_irq_ready(struct ctx *c)
{
 u32 tx=readl(c->dma_regs),rx=readl(c->dma_regs+0x30);
 u32 ts=readl(c->dma_regs+4),rs=readl(c->dma_regs+0x34);
 if((tx|rx)&4 || !(ts&3) || !(rs&3) || ((ts|rs)&0x770))return false;
 writel(tx|0x7000,c->dma_regs);
 writel(rx|0x7000,c->dma_regs+0x30);
 return (readl(c->dma_regs)&0x7000)==0x7000 &&
        (readl(c->dma_regs+0x30)&0x7000)==0x7000;
}

static void done(void *arg){ complete(arg); }
static ssize_t report_show(struct device *dev,struct device_attribute *attr,char *buf)
{
 struct ctx *c=dev_get_drvdata(dev);
 ssize_t n;
 mutex_lock(&c->lock);
 n=sysfs_emit(buf,"%s\n",c->report);
 mutex_unlock(&c->lock);
 return n;
}
static DEVICE_ATTR_RO(report);
static ssize_t selftest_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);
 struct dma_async_tx_descriptor *txd,*rxd;
 dma_cookie_t txcookie,rxcookie;
 unsigned int len,i; u64 t0,elapsed;
 unsigned long timeout;
 int ret=0,txstop,rxstop;
 if(kstrtouint(buf,10,&len)||len<4096||len>MAX_BYTES||len%4)return -EINVAL;
 mutex_lock(&c->lock);
 if(c->poisoned || c->ring_active){ret=-EBUSY;goto out;}
 c->cap_bytes=0;
 for(i=0;i<len;i++)((u8*)c->txbuf)[i]=(u8)((i*37)^(i>>8)^0x5a);
 memset(c->rxbuf,0,len);
 reinit_completion(&c->txdone);reinit_completion(&c->rxdone);
 if(!dma_irq_ready(c)){ret=-EIO;goto stop;}
 rxd=dmaengine_prep_slave_single(c->rx,c->rxdma,len,DMA_DEV_TO_MEM,DMA_PREP_INTERRUPT|DMA_CTRL_ACK);
 if(!rxd){ret=-EIO;goto stop;}
 rxd->callback=done;rxd->callback_param=&c->rxdone;
 rxcookie=dmaengine_submit(rxd);
 if(dma_submit_error(rxcookie)){ret=-EIO;goto stop;}
 txd=dmaengine_prep_slave_single(c->tx,c->txdma,len,DMA_MEM_TO_DEV,DMA_PREP_INTERRUPT|DMA_CTRL_ACK);
 if(!txd){ret=-EIO;goto stop;}
 txd->callback=done;txd->callback_param=&c->txdone;
 txcookie=dmaengine_submit(txd);
 if(dma_submit_error(txcookie)){ret=-EIO;goto stop;}
 dma_wmb();t0=ktime_get_ns();
 dma_async_issue_pending(c->rx);dma_async_issue_pending(c->tx);
 timeout=wait_for_completion_timeout(&c->rxdone,msecs_to_jiffies(2000));
 if(!timeout||!wait_for_completion_timeout(&c->txdone,msecs_to_jiffies(2000))){ret=-ETIMEDOUT;goto stop;}
 elapsed=ktime_get_ns()-t0;dma_rmb();
 if(dma_async_is_tx_complete(c->tx,txcookie,NULL,NULL)!=DMA_COMPLETE ||
    dma_async_is_tx_complete(c->rx,rxcookie,NULL,NULL)!=DMA_COMPLETE){ret=-EIO;goto stop;}
 for(i=0;i<len;i++)if(((u8*)c->rxbuf)[i]!=((u8*)c->txbuf)[i]){
   snprintf(c->report,sizeof(c->report),"FAIL mismatch=%u bytes=%u",i,len);
   ret=-EILSEQ;goto stop;
 }
 snprintf(c->report,sizeof(c->report),"PASS bytes=%u elapsed_ns=%llu errors=0",len,elapsed);
 goto out;
stop:
 dev_warn(dev,"loopback fail %d MM2S_CR=%08x SR=%08x CD=%08x TD=%08x S2MM_CR=%08x SR=%08x CD=%08x TD=%08x\n",ret,readl(c->dma_regs),readl(c->dma_regs+4),readl(c->dma_regs+8),readl(c->dma_regs+0x10),readl(c->dma_regs+0x30),readl(c->dma_regs+0x34),readl(c->dma_regs+0x38),readl(c->dma_regs+0x40));
 txstop=dmaengine_terminate_sync(c->tx);rxstop=dmaengine_terminate_sync(c->rx);
 if(txstop||rxstop||!dma_halted(c)){
  c->poisoned=true;snprintf(c->report,sizeof(c->report),"POISONED error=%d terminate=%d,%d; do not detach/reconfigure",ret,txstop,rxstop);
  /* Hold module reference to prevent normal unload if DMA cannot be stopped. */
  __module_get(THIS_MODULE);
 }else if(ret!=-EILSEQ)snprintf(c->report,sizeof(c->report),"FAIL error=%d terminated",ret);
out:
 mutex_unlock(&c->lock);
 return ret?ret:count;
}
static DEVICE_ATTR_WO(selftest);
static ssize_t capture_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);
 struct dma_async_tx_descriptor *rxd;
 dma_cookie_t cookie;
 unsigned int frames,interval,i,len,status;
 char extra;
 u32 prev=0,stamp;
 u64 t0,elapsed;
 int ret=0,stop;
 if(sscanf(buf,"%u %u %c",&frames,&interval,&extra)!=2 ||
    frames<1||frames>65535||interval<8||interval>32767||
    (u64)frames*interval>50000000ULL)return -EINVAL;
 len=frames*16;
 mutex_lock(&c->lock);
 if(c->poisoned || c->ring_active){ret=-EBUSY;goto out;}
 c->cap_bytes=0;c->cap_is_ring=false;
 writel(0,c->cap_regs);
 if(readl(c->cap_regs+8)!=0){ret=-EIO;goto out;}
 memset(c->rxbuf,0,len);
 reinit_completion(&c->rxdone);
 if(!dma_irq_ready(c)){ret=-EIO;goto stop_rx;}
 rxd=dmaengine_prep_slave_single(c->rx,c->rxdma,len,DMA_DEV_TO_MEM,DMA_PREP_INTERRUPT|DMA_CTRL_ACK);
 if(!rxd){ret=-EIO;goto stop_rx;}
 rxd->callback=done;rxd->callback_param=&c->rxdone;
 cookie=dmaengine_submit(rxd);
 if(dma_submit_error(cookie)){ret=-EIO;goto stop_rx;}
 dma_wmb();dma_async_issue_pending(c->rx);
 t0=ktime_get_ns();
 writel(0x80000000U|(interval<<16)|frames,c->cap_regs);
 readl(c->cap_regs);
 if(!wait_for_completion_timeout(&c->rxdone,msecs_to_jiffies(2000))){ret=-ETIMEDOUT;goto stop_rx;}
 elapsed=ktime_get_ns()-t0;
 status=readl(c->cap_regs+8);
 dma_rmb();
 if((status&0xf8000000U)!=0x40000000U || (status&0xffff)!=frames ||
    dma_async_is_tx_complete(c->rx,cookie,NULL,NULL)!=DMA_COMPLETE){ret=-EIO;goto stop_rx;}
 for(i=0;i<frames;i++){
  __le32 *frame=(__le32*)c->rxbuf+4*i;
  stamp=le32_to_cpu(frame[0]);
  if((i && stamp-prev!=interval) || (le32_to_cpu(frame[3])&~15U)){ret=-EILSEQ;goto stop_rx;}
  prev=stamp;
 }
 c->cap_bytes=len;
 snprintf(c->report,sizeof(c->report),"CAPTURE_PASS frames=%u interval=%u bytes=%u elapsed_ns=%llu errors=0",frames,interval,len,elapsed);
 writel(0,c->cap_regs);readl(c->cap_regs);
 goto out;
stop_rx:
 dev_warn(dev,"capture fail %d CR=%08x SR=%08x CD=%08x TD=%08x capture=%08x\n",ret,readl(c->dma_regs+0x30),readl(c->dma_regs+0x34),readl(c->dma_regs+0x38),readl(c->dma_regs+0x40),readl(c->cap_regs+8));
 stop=dmaengine_terminate_sync(c->rx);
 if(stop||!dma_halted(c)){
  c->poisoned=true;snprintf(c->report,sizeof(c->report),"POISONED capture error=%d terminate=%d",ret,stop);__module_get(THIS_MODULE);
 }else{
  status=readl(c->cap_regs+8);
  writel(0,c->cap_regs);readl(c->cap_regs);
  snprintf(c->report,sizeof(c->report),"FAIL capture error=%d status=0x%08x terminated",ret,status);
 }
out:
 mutex_unlock(&c->lock);
 return ret?ret:count;
}
static DEVICE_ATTR_WO(capture);
static ssize_t capture_data_read(struct file *file,struct kobject *kobj,struct bin_attribute *attr,char *buf,loff_t off,size_t count)
{
 struct ctx *c=dev_get_drvdata(kobj_to_dev(kobj));
 ssize_t n=0;
 if(off<0)return -EINVAL;
 mutex_lock(&c->lock);
 if(!c->poisoned && off<c->cap_bytes){
  n=min_t(size_t,count,c->cap_bytes-(size_t)off);
  memcpy(buf,(u8*)(c->cap_is_ring?c->ringcopy:c->rxbuf)+(size_t)off,n);
 }
 mutex_unlock(&c->lock);
 return n;
}
static struct bin_attribute capture_data_attr={
 .attr={.name="capture_data",.mode=0400},.size=MAX_BYTES,.read=capture_data_read
};

#define RING_PERIOD_BYTES (256*1024U)
#define RING_PERIOD_FRAMES (RING_PERIOD_BYTES/16U)
#define RING_PERIODS 16U
#define RING_BYTES (RING_PERIOD_BYTES*RING_PERIODS)
#define RING_IDLE_MS 1500U
#define RING_SENT_MASK 0x07ffffffU
#define CAP_ERR_MASK 0x38000000U
#define DMA_ERR_MASK 0x00000770U

static void ring_done(void *arg)
{
 struct ctx *c=arg;
 atomic_inc(&c->ring_callbacks);
 wake_up(&c->ring_wait);
}

/* Vendor terminate_all returns zero even if internal reset times out.
 * Verify actual halted/reset state, do not free memory on uncertainty.
 * Only DMAengine controls descriptor addresses, run and reset.
 * dma_irq_ready restores interrupt-enable bits before new submissions.
 */
static bool dma_halted(struct ctx *c)
{
 u32 a,b;int ret;
 ret=readl_poll_timeout(c->dma_regs+0x34,a,(a&1) && !(readl(c->dma_regs+0x30)&5),10,100000);
 if(ret)return false;
 ret=readl_poll_timeout(c->dma_regs+4,b,(b&1) && !(readl(c->dma_regs)&5),10,100000);
 return !ret;
}
static int ring_halt_locked(struct ctx *c)
{
 int ret;
 if(!c->ring_active)return c->poisoned?-EIO:0;
 cancel_delayed_work(&c->ring_expiry);
 ret=dmaengine_terminate_sync(c->rx);
 if(ret || !dma_halted(c)){
  c->poisoned=true;
  snprintf(c->report,sizeof(c->report),"POISONED cyclic terminate=%d; DMA not proven halted",ret);
  /* Keep module reference and DMA memory; no detach or reconfigure. */
  return -EIO;
 }
 writel(0,c->cap_regs);readl(c->cap_regs);
 dma_free_coherent(c->rxdev,RING_BYTES,c->ringbuf,c->ringdma);
 c->ringbuf=NULL;c->ring_active=false;module_put(THIS_MODULE);
 return 0;
}
static void ring_expire(struct work_struct *work)
{
 struct ctx *c=container_of(to_delayed_work(work),struct ctx,ring_expiry);
 mutex_lock(&c->lock);
 if(c->ring_active && !c->poisoned){
  if(time_before(jiffies,c->ring_deadline))
   mod_delayed_work(system_wq,&c->ring_expiry,c->ring_deadline-jiffies);
  else if(!ring_halt_locked(c))
   snprintf(c->report,sizeof(c->report),"RING_EXPIRED periods=%u terminated",c->ring_consumed);
 }
 mutex_unlock(&c->lock);
}
static int ring_begin_locked(struct ctx *c,unsigned int interval)
{
 struct dma_async_tx_descriptor *desc;
 dma_cookie_t cookie;
 int ret;
 if(c->poisoned||c->ring_active)return -EBUSY;
 if(interval<8||interval>1000)return -EINVAL;
 if(!(readl(c->dma_regs+0x34)&8)||!dma_has_cap(DMA_CYCLIC,c->rx->device->cap_mask))return -EOPNOTSUPP;
 if(dmaengine_terminate_sync(c->tx)||dmaengine_terminate_sync(c->rx)||!dma_halted(c)){
  c->poisoned=true;__module_get(THIS_MODULE);
  snprintf(c->report,sizeof(c->report),"POISONED pre-ring reset; DMA halt not proven");
  return -EIO;
 }
 if(!dma_irq_ready(c))return -EIO;
 /* Reset source before arming the first descriptor. */
 writel(0,c->cap_regs);readl(c->cap_regs);
 if(readl(c->cap_regs+8)!=0)return -EIO;
 c->cap_bytes=0;c->cap_is_ring=true;c->ring_interval=interval;c->ring_consumed=0;c->ring_beat=false;
 atomic_set(&c->ring_callbacks,0);
 c->ringbuf=dma_alloc_coherent(c->rxdev,RING_BYTES,&c->ringdma,GFP_KERNEL);
 if(!c->ringbuf)return -ENOMEM;
 memset(c->ringbuf,0,RING_BYTES);
 __module_get(THIS_MODULE);c->ring_active=true;
 desc=dmaengine_prep_dma_cyclic(c->rx,c->ringdma,RING_BYTES,RING_PERIOD_BYTES,DMA_DEV_TO_MEM,DMA_PREP_INTERRUPT|DMA_CTRL_ACK);
 if(!desc){ret=-EIO;goto fail;}
 desc->callback=ring_done;desc->callback_param=c;
 cookie=dmaengine_submit(desc);
 if(dma_submit_error(cookie)){ret=-EIO;goto fail;}
 c->ring_cookie=cookie;
 dma_wmb();dma_async_issue_pending(c->rx);
 if(!(readl(c->dma_regs+0x30)&0x10)){ret=-EIO;goto fail;}
 c->ring_t0=ktime_get_ns();
 writel(0x80000000U|(interval<<16),c->cap_regs);readl(c->cap_regs);
 c->ring_deadline=jiffies+msecs_to_jiffies(RING_IDLE_MS);
 mod_delayed_work(system_wq,&c->ring_expiry,msecs_to_jiffies(RING_IDLE_MS));
 snprintf(c->report,sizeof(c->report),"RING_RUNNING interval=%u period_bytes=%u ring_bytes=%u",interval,RING_PERIOD_BYTES,RING_BYTES);
 return 0;
fail:
 if(ring_halt_locked(c))return -EIO;
 snprintf(c->report,sizeof(c->report),"FAIL ring start=%d terminated",ret);
 return ret;
}
static int ring_next_locked(struct ctx *c)
{
 unsigned int n,i,produced,status,after,offset,lag,callback_lag;
 __le32 *data;
 u32 expected,actual;
 int ret=-EIO;
 if(!c->ring_active||c->poisoned)return -EIO;
 n=c->ring_consumed;
 c->cap_bytes=0;
 if(!wait_event_timeout(c->ring_wait,(u32)((u32)atomic_read(&c->ring_callbacks)-n)!=0,msecs_to_jiffies(1500))){ret=-ETIMEDOUT;goto fail;}
 status=readl(c->cap_regs+8);produced=status&RING_SENT_MASK;
 if(!(status&0x80000000U)||(status&CAP_ERR_MASK)||(readl(c->dma_regs+0x34)&DMA_ERR_MASK)){ret=-EIO;goto fail;}
 /* Require both a completed DMA callback and source frame count. Detect producer lapping
  * the consumer before and after copying. Every frame's exact timestamp is also checked.
  */
 lag=(produced-n*RING_PERIOD_FRAMES)&RING_SENT_MASK;
 callback_lag=(u32)atomic_read(&c->ring_callbacks)-n;
 if(lag<RING_PERIOD_FRAMES){ret=-EIO;goto fail;}
 if(lag>=RING_PERIODS*RING_PERIOD_FRAMES||callback_lag>=RING_PERIODS){ret=-EOVERFLOW;goto fail;}
 offset=(n%RING_PERIODS)*RING_PERIOD_BYTES;
 dma_rmb();memcpy(c->ringcopy,(u8*)c->ringbuf+offset,RING_PERIOD_BYTES);dma_rmb();
 status=readl(c->cap_regs+8);after=status&RING_SENT_MASK;
 lag=(after-n*RING_PERIOD_FRAMES)&RING_SENT_MASK;
 if(!(status&0x80000000U)||(status&CAP_ERR_MASK)||lag>=RING_PERIODS*RING_PERIOD_FRAMES){ret=-EOVERFLOW;goto fail;}
 data=c->ringcopy;
 expected=n*RING_PERIOD_FRAMES*c->ring_interval+c->ring_interval-1;
 for(i=0;i<RING_PERIOD_FRAMES;i++){
  actual=le32_to_cpu(data[i*4]);
  if(actual!=expected||(le32_to_cpu(data[i*4+3])&~15U)){ret=-EILSEQ;goto fail;}
  expected+=c->ring_interval;
 }
 c->cap_bytes=RING_PERIOD_BYTES;c->ring_consumed=n+1;
 c->ring_beat=!c->ring_beat;
 writel(0x80000000U|(c->ring_interval<<16)|c->ring_beat,c->cap_regs);readl(c->cap_regs);
 c->ring_deadline=jiffies+msecs_to_jiffies(RING_IDLE_MS);
 mod_delayed_work(system_wq,&c->ring_expiry,msecs_to_jiffies(RING_IDLE_MS));
 snprintf(c->report,sizeof(c->report),"RING_PERIOD seq=%u frames=%u produced=%u callbacks=%d errors=0",n,RING_PERIOD_FRAMES,after,atomic_read(&c->ring_callbacks));
 return 0;
fail:
 status=readl(c->cap_regs+8);
 dev_warn(c->rxdev,"ring fail %d CR=%08x SR=%08x CD=%08x TD=%08x capture=%08x\n",ret,readl(c->dma_regs+0x30),readl(c->dma_regs+0x34),readl(c->dma_regs+0x38),readl(c->dma_regs+0x40),status);
 if(ring_halt_locked(c))return -EIO;
 snprintf(c->report,sizeof(c->report),"FAIL ring=%d period=%u status=0x%08x callbacks=%d terminated",ret,n,status,atomic_read(&c->ring_callbacks));
 return ret;
}
static ssize_t ring_start_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);unsigned int interval;int ret;
 if(kstrtouint(buf,10,&interval))return -EINVAL;
 mutex_lock(&c->lock);ret=ring_begin_locked(c,interval);mutex_unlock(&c->lock);
 return ret?ret:count;
}
static DEVICE_ATTR_WO(ring_start);
static ssize_t ring_next_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);int ret;unsigned int v;
 if(kstrtouint(buf,10,&v)||v!=1)return -EINVAL;
 mutex_lock(&c->lock);ret=ring_next_locked(c);mutex_unlock(&c->lock);
 return ret?ret:count;
}
static DEVICE_ATTR_WO(ring_next);
static ssize_t ring_stop_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);int ret;unsigned int v;
 if(kstrtouint(buf,10,&v)||v!=1)return -EINVAL;
 mutex_lock(&c->lock);
 ret=ring_halt_locked(c);
 if(!ret)snprintf(c->report,sizeof(c->report),"RING_STOPPED periods=%u terminated",c->ring_consumed);
 mutex_unlock(&c->lock);return ret?ret:count;
}
static DEVICE_ATTR_WO(ring_stop);
static ssize_t ringtest_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);
 unsigned int periods,interval,i;char extra;int ret,stop;
 u64 elapsed,bytes;
 if(sscanf(buf,"%u %u %c",&periods,&interval,&extra)!=2||periods<1||periods>65536||
    interval<8||interval>1000||(u64)periods*RING_PERIOD_FRAMES*interval>12000000000ULL)return -EINVAL;
 mutex_lock(&c->lock);
 ret=ring_begin_locked(c,interval);if(ret)goto out;
 for(i=0;i<periods;i++){
  ret=ring_next_locked(c);if(ret)goto out;
  if(signal_pending(current)){ret=-EINTR;if(ring_halt_locked(c))ret=-EIO;else snprintf(c->report,sizeof(c->report),"FAIL ring interrupted terminated");goto out;}
  cond_resched();
 }
 elapsed=ktime_get_ns()-c->ring_t0;
 bytes=(u64)periods*RING_PERIOD_BYTES;
 stop=ring_halt_locked(c);if(stop){ret=stop;goto out;}
 snprintf(c->report,sizeof(c->report),"RING_PASS periods=%u wraps=%u bytes=%llu elapsed_ns=%llu callbacks=%d errors=0 terminated",periods,periods/RING_PERIODS,bytes,elapsed,atomic_read(&c->ring_callbacks));
out:
 mutex_unlock(&c->lock);return ret?ret:count;
}
static DEVICE_ATTR_WO(ringtest);
static ssize_t guard_status_show(struct device *dev,struct device_attribute *attr,char *buf)
{
 struct ctx *c=dev_get_drvdata(dev);
 return sysfs_emit(buf,"0x%08x\n",readl(c->safety_regs+8));
}
static DEVICE_ATTR_RO(guard_status);
/* Physical permit remains a hard prerequisite. Each explicit arm creates
 * a single process-owned lease; a heartbeat can never arm/rearm the guard.
 * Driver does not assert external permission or automatically feed watchdog. */
static void guard_off(struct ctx *c)
{
 writel(0,c->safety_regs);readl(c->safety_regs);
 c->guard_owner=0;c->guard_beat=false;
}
static ssize_t guard_disarm_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);unsigned int v;
 if(kstrtouint(buf,10,&v)||v!=1)return -EINVAL;
 mutex_lock(&c->guard_lock);guard_off(c);mutex_unlock(&c->guard_lock);
 return count;
}
static DEVICE_ATTR_WO(guard_disarm);
static ssize_t guard_arm_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);unsigned int v,status;int ret=0;
 if(kstrtouint(buf,10,&v)||v!=1)return -EINVAL;
 mutex_lock(&c->lock);mutex_lock(&c->guard_lock);
 if(c->poisoned||c->ring_active){ret=-EBUSY;goto out;}
 status=readl(c->safety_regs+8);
 if(status&1){ret=-EBUSY;goto out;}
 if((status&6)!=6){ret=-EPERM;goto out;}
 guard_off(c);udelay(1);
 if((readl(c->safety_regs+8)&15)!=14){ret=-EPERM;goto out;}
 writel(0x53414600U,c->safety_regs);readl(c->safety_regs);udelay(1);
 if((readl(c->safety_regs+8)&7)!=7){guard_off(c);ret=-EIO;goto out;}
 c->guard_owner=task_tgid_nr(current);
out:
 mutex_unlock(&c->guard_lock);mutex_unlock(&c->lock);
 return ret?ret:count;
}
static DEVICE_ATTR_WO(guard_arm);
static ssize_t guard_heartbeat_store(struct device *dev,struct device_attribute *attr,const char *buf,size_t count)
{
 struct ctx *c=dev_get_drvdata(dev);unsigned int v;int ret=0;
 if(kstrtouint(buf,10,&v)||v!=1)return -EINVAL;
 mutex_lock(&c->guard_lock);
 if(!c->guard_owner||c->guard_owner!=task_tgid_nr(current)){ret=-EPERM;goto out;}
 if((readl(c->safety_regs+8)&7)!=7){guard_off(c);ret=-EIO;goto out;}
 c->guard_beat=!c->guard_beat;
 writel(0x53414600U|c->guard_beat,c->safety_regs);readl(c->safety_regs);udelay(1);
 if((readl(c->safety_regs+8)&7)!=7){guard_off(c);ret=-EIO;}
out:
 mutex_unlock(&c->guard_lock);return ret?ret:count;
}
static DEVICE_ATTR_WO(guard_heartbeat);

static struct attribute *attrs_attrs[]={&dev_attr_report.attr,&dev_attr_selftest.attr,&dev_attr_capture.attr,&dev_attr_ring_start.attr,&dev_attr_ring_next.attr,&dev_attr_ring_stop.attr,&dev_attr_ringtest.attr,&dev_attr_guard_status.attr,&dev_attr_guard_disarm.attr,&dev_attr_guard_arm.attr,&dev_attr_guard_heartbeat.attr,NULL};
ATTRIBUTE_GROUPS(attrs);
static int probe(struct platform_device *pdev)
{
 struct device *dev=&pdev->dev;
 struct ctx *c=devm_kzalloc(dev,sizeof(*c),GFP_KERNEL);
 int ret;struct device_node *np;struct resource res;
 if(!c)return -ENOMEM;
 c->cap_regs=devm_platform_ioremap_resource(pdev,0);
 if(IS_ERR(c->cap_regs))return PTR_ERR(c->cap_regs);
 c->safety_regs=devm_platform_ioremap_resource(pdev,1);
 if(IS_ERR(c->safety_regs))return PTR_ERR(c->safety_regs);
 np=of_parse_phandle(dev->of_node,"dmas",0);
 if(!np)return -EINVAL;
 ret=of_address_to_resource(np,0,&res);of_node_put(np);
 if(ret||res.start!=0x40400000||resource_size(&res)!=0x10000)return -EINVAL;
 c->dma_regs=devm_ioremap(dev,res.start,resource_size(&res));
 if(!c->dma_regs)return -ENOMEM;
 if(!(readl(c->dma_regs+0x34)&8))return -ENODEV;
 writel(0,c->safety_regs);readl(c->safety_regs);
 writel(0,c->cap_regs);
 init_waitqueue_head(&c->ring_wait);INIT_DELAYED_WORK(&c->ring_expiry,ring_expire);
 mutex_init(&c->lock);mutex_init(&c->guard_lock);init_completion(&c->txdone);init_completion(&c->rxdone);
 c->tx=dma_request_chan(dev,"tx");
 if(IS_ERR(c->tx))return PTR_ERR(c->tx);
 c->rx=dma_request_chan(dev,"rx");
 if(IS_ERR(c->rx)){ret=PTR_ERR(c->rx);goto tx;}
 c->txdev=dmaengine_get_dma_device(c->tx);c->rxdev=dmaengine_get_dma_device(c->rx);
 c->txbuf=dma_alloc_coherent(c->txdev,MAX_BYTES,&c->txdma,GFP_KERNEL);
 if(!c->txbuf){ret=-ENOMEM;goto rx;}
 c->rxbuf=dma_alloc_coherent(c->rxdev,MAX_BYTES,&c->rxdma,GFP_KERNEL);
 if(!c->rxbuf){ret=-ENOMEM;goto free_tx;}
 c->ringcopy=kvzalloc(RING_PERIOD_BYTES,GFP_KERNEL);
 if(!c->ringcopy){ret=-ENOMEM;goto free_rx;}
 strcpy(c->report,"READY");platform_set_drvdata(pdev,c);
 ret=sysfs_create_bin_file(&dev->kobj,&capture_data_attr);
 if(ret)goto free_copy;
 dev_info(dev,"AX7020 SG cyclic DMA and local guard ready\n");
 return 0;
free_copy:kvfree(c->ringcopy);
free_rx:dma_free_coherent(c->rxdev,MAX_BYTES,c->rxbuf,c->rxdma);
free_tx:dma_free_coherent(c->txdev,MAX_BYTES,c->txbuf,c->txdma);
rx:dma_release_channel(c->rx);
tx:dma_release_channel(c->tx);
 return ret;
}
static int remove_dev(struct platform_device *pdev)
{
 struct ctx *c=platform_get_drvdata(pdev);
 /* Normal detach is only allowed after a quiescent transaction. */
 cancel_delayed_work_sync(&c->ring_expiry);
 sysfs_remove_bin_file(&pdev->dev.kobj,&capture_data_attr);
 mutex_lock(&c->lock);
 if(c->poisoned||c->ring_active){mutex_unlock(&c->lock);return -EBUSY;}
 mutex_lock(&c->guard_lock);guard_off(c);mutex_unlock(&c->guard_lock);
 dmaengine_synchronize(c->tx);dmaengine_synchronize(c->rx);
 dma_free_coherent(c->txdev,MAX_BYTES,c->txbuf,c->txdma);
 dma_free_coherent(c->rxdev,MAX_BYTES,c->rxbuf,c->rxdma);
 kvfree(c->ringcopy);
 dma_release_channel(c->rx);dma_release_channel(c->tx);
 mutex_unlock(&c->lock);
 return 0;
}
static const struct of_device_id matches[]={ {.compatible="alinx,ax7020-dma-ring-v1"},{} };
MODULE_DEVICE_TABLE(of,matches);
static struct platform_driver drv={
 .probe=probe,.remove=remove_dev,
 .driver={.name="ax7020_dma_ring",.of_match_table=matches,.dev_groups=attrs_groups,.suppress_bind_attrs=true}
};
module_platform_driver(drv);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("AX7020 AXI SG cyclic DMA and local output guard");
