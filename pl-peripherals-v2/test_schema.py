import importlib.util,types
from pathlib import Path
orig=importlib.util.spec_from_file_location
spec=orig('per2',Path('periphctl-v2.py').resolve())
class Loader:
 def create_module(self,s):return None
 def exec_module(self,m):m.PROFILES={}
def patched(name,location,*a,**k):
 if name=='plctl_v2':return importlib.util.spec_from_loader(name,Loader())
 return orig(name,location,*a,**k)
importlib.util.spec_from_file_location=patched
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);importlib.util.spec_from_file_location=orig
def entry(ch=0,**kw):
 d={'channel':ch,'mode':'digital','duration_ms':100};d.update(kw);return d
def plan(*e):return {'schema':2,'channels':list(e)}
assert len(m.validate(plan(*(entry(c) for c in range(68)))))==68
bad=[{},plan(),plan(entry(68)),plan(entry(-1)),plan(entry(True)),plan(entry(),entry()),plan(entry(duration_ms=0)),plan(entry(duration_ms=3001)),plan(entry(mode='pwm')),plan(entry(mode='pwm',period_us=20,high_us=21)),plan(entry(drive=1)),plan(entry(extra=True)),{'schema':True,'channels':[entry()]},plan(entry(mode=[])),plan(entry(mode='pwm',period_us=19,high_us=1))]
for d in bad:
 try:m.validate(d)
 except ValueError:continue
 raise AssertionError('invalid accepted')
print('PER2_SCHEMA_PASS valid=68 channels invalid_cases='+str(len(bad)))
