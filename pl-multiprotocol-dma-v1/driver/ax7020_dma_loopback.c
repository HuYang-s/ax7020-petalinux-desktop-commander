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
#define MAX_BYTES (1024*1024)
struct ctx {
 struct dma_chan *tx,*rx;
 struct device *txdev,*rxdev;
 struct mutex lock;
 struct completion txdone,rxdone;
 void *txbuf,*rxbuf;
 dma_addr_t txdma,rxdma;
 bool poisoned;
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
static struct attribute *attrs_attrs[]={&dev_attr_report.attr,&dev_attr_selftest.attr,NULL};
ATTRIBUTE_GROUPS(attrs);
static int probe(struct platform_device *pdev)
{
 struct device *dev=&pdev->dev;
 struct ctx *c=devm_kzalloc(dev,sizeof(*c),GFP_KERNEL);
 int ret;
 if(!c)return -ENOMEM;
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
 dev_info(dev,"AX7020 bounded DMA loopback ready\n");
 return 0;
free_tx:dma_free_coherent(c->txdev,MAX_BYTES,c->txbuf,c->txdma);
rx:dma_release_channel(c->rx);
tx:dma_release_channel(c->tx);
 return ret;
}
static int remove_dev(struct platform_device *pdev)
{
 struct ctx *c=platform_get_drvdata(pdev);
 /* Normal detach is only allowed after a quiescent transaction. */
 mutex_lock(&c->lock);
 if(c->poisoned){mutex_unlock(&c->lock);return -EBUSY;}
 dmaengine_synchronize(c->tx);dmaengine_synchronize(c->rx);
 dma_free_coherent(c->txdev,MAX_BYTES,c->txbuf,c->txdma);
 dma_free_coherent(c->rxdev,MAX_BYTES,c->rxbuf,c->rxdma);
 dma_release_channel(c->rx);dma_release_channel(c->tx);
 mutex_unlock(&c->lock);
 return 0;
}
static const struct of_device_id matches[]={ {.compatible="alinx,ax7020-dma-loopback-v1"},{} };
MODULE_DEVICE_TABLE(of,matches);
static struct platform_driver drv={
 .probe=probe,.remove=remove_dev,
 .driver={.name="ax7020_dma_loopback",.of_match_table=matches,.dev_groups=attrs_groups,.suppress_bind_attrs=true}
};
module_platform_driver(drv);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("AX7020 bounded AXI DMA loopback test");
