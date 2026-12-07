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
#define MAX_BYTES (1024*1024)
struct ctx {
 struct dma_chan *tx,*rx;
 struct device *txdev,*rxdev;
 struct mutex lock;
 struct completion txdone,rxdone;
 void *txbuf,*rxbuf;
 dma_addr_t txdma,rxdma;
 bool poisoned;
 void __iomem *cap_regs;
 size_t cap_bytes;
 char report[160];
};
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
 if(c->poisoned){ret=-EIO;goto out;}
 c->cap_bytes=0;
 for(i=0;i<len;i++)((u8*)c->txbuf)[i]=(u8)((i*37)^(i>>8)^0x5a);
 memset(c->rxbuf,0,len);
 reinit_completion(&c->txdone);reinit_completion(&c->rxdone);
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
 txstop=dmaengine_terminate_sync(c->tx);rxstop=dmaengine_terminate_sync(c->rx);
 if(txstop||rxstop){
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
 if(c->poisoned){ret=-EIO;goto out;}
 c->cap_bytes=0;
 writel(0,c->cap_regs);
 if(readl(c->cap_regs+8)!=0){ret=-EIO;goto out;}
 memset(c->rxbuf,0,len);
 reinit_completion(&c->rxdone);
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
 stop=dmaengine_terminate_sync(c->rx);
 if(stop){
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
  memcpy(buf,(u8*)c->rxbuf+(size_t)off,n);
 }
 mutex_unlock(&c->lock);
 return n;
}
static struct bin_attribute capture_data_attr={
 .attr={.name="capture_data",.mode=0400},.size=MAX_BYTES,.read=capture_data_read
};

static struct attribute *attrs_attrs[]={&dev_attr_report.attr,&dev_attr_selftest.attr,&dev_attr_capture.attr,NULL};
ATTRIBUTE_GROUPS(attrs);
static int probe(struct platform_device *pdev)
{
 struct device *dev=&pdev->dev;
 struct ctx *c=devm_kzalloc(dev,sizeof(*c),GFP_KERNEL);
 int ret;
 if(!c)return -ENOMEM;
 c->cap_regs=devm_platform_ioremap_resource(pdev,0);
 if(IS_ERR(c->cap_regs))return PTR_ERR(c->cap_regs);
 writel(0,c->cap_regs);
 mutex_init(&c->lock);init_completion(&c->txdone);init_completion(&c->rxdone);
 c->tx=dma_request_chan(dev,"tx");
 if(IS_ERR(c->tx))return PTR_ERR(c->tx);
 c->rx=dma_request_chan(dev,"rx");
 if(IS_ERR(c->rx)){ret=PTR_ERR(c->rx);goto tx;}
 c->txdev=dmaengine_get_dma_device(c->tx);c->rxdev=dmaengine_get_dma_device(c->rx);
 c->txbuf=dma_alloc_coherent(c->txdev,MAX_BYTES,&c->txdma,GFP_KERNEL);
 if(!c->txbuf){ret=-ENOMEM;goto rx;}
 c->rxbuf=dma_alloc_coherent(c->rxdev,MAX_BYTES,&c->rxdma,GFP_KERNEL);
 if(!c->rxbuf){ret=-ENOMEM;goto free_tx;}
 strcpy(c->report,"READY");platform_set_drvdata(pdev,c);
 ret=sysfs_create_bin_file(&dev->kobj,&capture_data_attr);
 if(ret)goto free_rx;
 dev_info(dev,"AX7020 bounded DMA capture/loopback ready\n");
 return 0;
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
 sysfs_remove_bin_file(&pdev->dev.kobj,&capture_data_attr);
 mutex_lock(&c->lock);
 if(c->poisoned){mutex_unlock(&c->lock);return -EBUSY;}
 dmaengine_synchronize(c->tx);dmaengine_synchronize(c->rx);
 dma_free_coherent(c->txdev,MAX_BYTES,c->txbuf,c->txdma);
 dma_free_coherent(c->rxdev,MAX_BYTES,c->rxbuf,c->rxdma);
 dma_release_channel(c->rx);dma_release_channel(c->tx);
 mutex_unlock(&c->lock);
 return 0;
}
static const struct of_device_id matches[]={ {.compatible="alinx,ax7020-dma-capture-v1"},{} };
MODULE_DEVICE_TABLE(of,matches);
static struct platform_driver drv={
 .probe=probe,.remove=remove_dev,
 .driver={.name="ax7020_dma_capture",.of_match_table=matches,.dev_groups=attrs_groups,.suppress_bind_attrs=true}
};
module_platform_driver(drv);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("AX7020 bounded AXI DMA capture and loopback");
