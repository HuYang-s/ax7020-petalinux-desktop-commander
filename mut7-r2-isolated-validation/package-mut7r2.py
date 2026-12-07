from pathlib import Path
import hashlib,json,re,zipfile,xml.etree.ElementTree as E,subprocess,shutil
root=Path.cwd()
log=(root/'build-mut7r2.log').read_text(errors='replace')
assert 'AXI_CONTROL_BUILD_PASS' in log and 'BENCH_IOBUF_COUNT=67' in log and 'MUT7R2_MASK_PARAMETER_NOT_EXPORTED' in log
m=re.findall(r'^AXI_CONTROL WNS=([-.\d]+) WHS=([-.\d]+)',log,re.M)
assert m and all(float(x)>=0 for x in m[-1]),m
assert (root/'axi_control.bit').is_file() and (root/'axi_control.xsa').is_file()
with zipfile.ZipFile(root/'axi_control.xsa') as z:
 r=E.fromstring(z.read(next(n for n in z.namelist() if n.endswith('.hwh'))))
 d=next(x for x in r.iter('MODULE') if x.get('INSTANCE')=='dma')
 a={q.get('NAME'):q.get('VALUE') for q in d.findall('./PARAMETERS/PARAMETER')}
 assert a['C_INCLUDE_SG']=='1' and a['C_SG_INCLUDE_STSCNTRL_STRM']=='0'
s=(root/'peripheral_core.v').read_text()
assert "BENCH_DIRECT_MASK=68'hbffb7ffd7fffffffe" in s and "32'h4d375232" in s
subprocess.run([r'C:\Xilinx\Vivado\2023.1\bin\bootgen.bat','-image','bitstream.bif','-arch','zynq','-process_bitstream','bin','-w','on'],check=True)
out=root/'transfer';out.mkdir(exist_ok=True)
shutil.copy2(root/'axi_control.bit.bin',out/'mut7r2.bit.bin')
p=Path(r'C:\Users\admine\Downloads\AX7020-PetaLinux-SD\github-systemd-20261207\pl-multiprotocol-ring-v1\firmware')
shutil.copy2(p/'axi_control.dts',out/'axi_control.dts')
sha=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
manifest={'board':'AX7020','design':'multi_ring_direct_ordinary_r2','sha256':{n:sha(out/n) for n in ('mut7r2.bit.bin','axi_control.dts')}}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print('MUT7R2_PACKAGE_PASS',json.dumps(manifest),'WNS_WHS',m[-1])


