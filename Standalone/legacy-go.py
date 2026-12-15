#!/usr/bin/env python3
import argparse, datetime, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile
from pathlib import Path
HOME = Path.home()
ENV = dict(os.environ, PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:"+os.environ.get("PATH",""))
DEV = Path("/Applications/Xcode-13.4.1.app/Contents/Developer")
def configure(xcode):
    global DEV
    DEV = Path(xcode).expanduser().resolve()/"Contents/Developer"
    ENV["DEVELOPER_DIR"] = str(DEV)
def resolve_layout(path):
    path = Path(path).expanduser().resolve()
    data = json.loads(path.read_text())
    return path.parent, data
def check(c, **kw):
    return subprocess.check_output([str(x) for x in c],env=ENV,**kw)
def log(*a):
    print(*a,flush=True)
def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")+"-"+str(os.getpid())
def run(c,**kw):
    log("EXEC",shlex.join([str(x) for x in c]))
    subprocess.run([str(x) for x in c],env=ENV,check=True,**kw)
def sha(b): return hashlib.sha256(b).hexdigest()

GO_TOOL_HOOK='#!/usr/bin/env python3\nimport os,sys,pathlib,re\nargs=sys.argv[1:]\nif not args:sys.exit(91)\nexe=pathlib.Path(args[0]).name\nif exe=="compile":\n    for a in args[1:]:\n        if a.endswith("_cgo_gotypes.go"):\n            f=pathlib.Path(a)\n            src=f.read_text(encoding="utf-8")\n            if re.search(r"(?m)^package\\s+main\\b",src) and "//go:cgo_export_static" in src:\n                directives=["//go:cgo_export_static _gonative_ios_arm_start _gonative_ios_arm_start",\n                            "//go:cgo_import_static _gonative_ios5_syscallN_bridge"]\n                for directive in directives:\n                    if directive not in src:src+="\\n"+directive+"\\n"\n                f.write_text(src,encoding="utf-8")\n                break\nif exe=="link":args[0]=__LINKER_LITERAL__\nos.execv(args[0],args)\n'
def prepare_runtime_overlay(GOROOT, work, ov):
  def need(ok,why):
    if not ok: raise RuntimeError(why)
  def note(value):
    log("RUNTIME",value)
  # A timeval returns microseconds; Go's walltime contract is nanoseconds.
  # Only apply a factor of 1000 if a verified gettimeofday trampoline writes
  # timeval into the timespec passed to the Go wrapper without scaling.
  keygo=GOROOT/'src/runtime/sys_darwin.go'
  keyasm=GOROOT/'src/runtime/sys_darwin_arm.s'
  effgo=Path(ov['Replace'].get(str(keygo),str(keygo)))
  effasm=Path(ov['Replace'].get(str(keyasm),str(keyasm)))
  need(effgo.is_file() and effasm.is_file(), 'CLOCK_RUNTIME_SOURCE_NOT_FOUND')
  gotext=effgo.read_text(encoding='utf-8')
  asmtext=effasm.read_text(encoding='utf-8')
  def go_walltime_body(t):
   f=list(re.finditer(r'(?ms)^func walltime(?:1)?\(\) \(int64, int32\) \{.*?^\}',t))
   need(len(f)==1,'GO_WALLTIME_NOT_UNIQUE')
   return f[0],f[0].group(0)
  gfmatch,fn=go_walltime_body(gotext)
  # Extract the exact ARMv7 walltime trampoline to distinguish gettimeofday
  # from clock_gettime and forbid dangerous double-conversion.
  asmfn=list(re.finditer(r'(?ms)^TEXT\s+[^\n]*walltime_trampoline\(SB\)[^\n]*\n.*?(?=^TEXT\s|\Z)',asmtext))
  need(len(asmfn)==1,'ARMV7_WALLTIME_TRAMPOLINE_NOT_UNIQUE')
  assembly=asmfn[0].group(0)
  uses_timeval=bool(re.search(r'(?i)(?:libc_)?gettimeofday',assembly))
  uses_timespec=bool(re.search(r'(?i)(?:libc_)?clock_gettime',assembly))
  need(not (uses_timeval and uses_timespec), 'CLOCK_TRAMPOLINE_MIXED_BACKENDS')
  need(uses_timeval or uses_timespec,'CLOCK_TRAMPOLINE_BACKEND_UNKNOWN')
  note('CLOCK_TRAMPOLINE='+('GETTIMEOFDAY' if uses_timeval else 'CLOCK_GETTIME'))
  note('CLOCK_EFFECTIVE_GO_SOURCE='+str(effgo))
  note('CLOCK_EFFECTIVE_ARMV7_SOURCE='+str(effasm))
  # Existing ARM code may already scale the microseconds. Restrict automatic
  # patch to a direct ABI pass-through with no multiplier in the trampoline.
  scaled_asm=bool(re.search(r'(?i)(?:\$1000|\$0x3e8|\b1000\b|\b0x3e8\b|\bMUL\b|\bSMULL\b)',assembly))
  return_ns=r'(?m)^(\s*)return (t\.tv_sec|int64\(t\.tv_sec\)), int32\(t\.tv_nsec\)\s*$'
  return_us=r'(?m)^(\s*)return (t\.tv_sec|int64\(t\.tv_sec\)), (?:int32\(t\.tv_usec\)|t\.tv_usec)\s*$'
  unscaled_ns=list(re.finditer(return_ns,fn))
  unscaled_us=list(re.finditer(return_us,fn))
  already_scaled=bool(re.search(r'return[^\n]*\b1000\b',fn))
  if uses_timeval and not scaled_asm and len(unscaled_ns)==1 and not already_scaled:
   # On 32-bit Darwin, timeval and timespec have sec/subsec at the same
   # offsets. The trampoline writes microseconds in the tv_nsec slot.
   m=unscaled_ns[0]
   repl=m.group(1)+'return '+m.group(2)+', int32(t.tv_nsec * 1000)'
   fixed_fn=fn[:m.start()]+repl+fn[m.end():]
   fixed=gotext[:gfmatch.start()]+fixed_fn+gotext[gfmatch.end():]
   need(fixed.count('tv_nsec * 1000')==gotext.count('tv_nsec * 1000')+1,'CLOCK_PATCH_AMBIGUOUS')
   fixedpath=work/'sys_darwin-armv7-ios5-time-abi.go'
   fixedpath.write_text(fixed,encoding='utf-8')
   ov['Replace'][str(keygo)]=str(fixedpath)
   note('CLOCK_ABI_FIX=GETTIMEOFDAY_MICROSECONDS_TO_NANOSECONDS')
  elif uses_timeval and not scaled_asm and len(unscaled_us)==1 and not already_scaled:
   m=unscaled_us[0]
   repl=m.group(1)+'return '+m.group(2)+', int32(t.tv_usec * 1000)'
   fixed_fn=fn[:m.start()]+repl+fn[m.end():]
   fixed=gotext[:gfmatch.start()]+fixed_fn+gotext[gfmatch.end():]
   fixedpath=work/'sys_darwin-armv7-ios5-time-abi.go'
   fixedpath.write_text(fixed,encoding='utf-8')
   ov['Replace'][str(keygo)]=str(fixedpath)
   note('CLOCK_ABI_FIX=TIMEVAL_MICROSECONDS_TO_NANOSECONDS')
  elif (uses_timespec or scaled_asm or already_scaled) and not (uses_timeval and not scaled_asm and unscaled_ns):
   note('CLOCK_ABI_FIX=EXISTING_CONVERSION_PRESERVED')
   note('CLOCK_RESULT=UNCHANGED_ALREADY_IMPLEMENTED')
  else:
   need(False,'CLOCK_ABI_AMBIGUOUS_STOP_WITHOUT_UNSAFE_PATCH')
  # runtime.nanotime1 is NOSPLIT, but a dynamic 64-bit / on
  # ARMv7 calls runtime.int64div, which can grow the stack while the
  # goroutine is in exitsyscall (throwsplit=1). Use only shifts/subtracts.
  clock=Path(ov['Replace'].get(str(keygo),str(keygo)))
  clocktext=clock.read_text(encoding='utf-8')
  marker='t /= int64(r.denom)'
  need(clocktext.count(marker)==1,'NANOTIME_DIV_ANCHOR_CHANGED')
  fn=list(re.finditer(r'(?ms)^func nanotime1\(\) int64 \{.*?^\}',clocktext))
  need(len(fn)==1 and marker in fn[0].group(0),'NANOTIME_FUNCTION_MISMATCH')
  near=clocktext[max(0,fn[0].start()-85):fn[0].start()]
  need('//go:nosplit' in near,'NANOTIME_MUST_BE_NOSPLIT')
  helper='''
// 64/32 unsigned division without compiler-inserted runtime.int64div.
// NOSPLIT is required because nanotime1 is called during exitsyscall.
//go:nosplit
func legacyGoDiv64by32(n uint64, d uint32) uint64 {
    var q uint64
    var r uint64
    div := uint64(d)
    for i := 0; i < 64; i++ {
        r = (r << 1) | (n >> 63)
        n <<= 1
        q <<= 1
        if r >= div {
            r -= div
            q |= 1
        }
    }
    return q
}
'''
  need('legacyGoDiv64by32' not in clocktext,'NANOTIME_ALREADY_PATCHED')
  # r.t is a nonnegative monotonic counter; reject invalid timebase divisors
  # instead of silently producing an untrusted clock value.
  repl='if r.denom == 0 { throw("runtime: invalid mach timebase denominator") }; t = int64(legacyGoDiv64by32(uint64(t), r.denom))'
  patched=clocktext.replace(marker,repl,1)+'\n'+helper
  patchfile=work/'sys_darwin-ios5-time.go'
  patchfile.write_text(patched,encoding='utf-8')
  ov['Replace'][str(keygo)]=str(patchfile)
  note('NANOTIME_INT64DIV_FIX=NOSPLIT_BITWISE_DIVISION')
  def runtime_source(rel):
   key=GOROOT/'src/runtime'/rel
   p=Path(ov['Replace'].get(str(key),str(key)))
   need(p.is_file(),'RUNTIME_SOURCE_MISSING_'+rel)
   text=p.read_text(encoding='utf-8')
   note('RUNTIME_INPUT='+str(p)+' SHA256='+hashlib.sha256(p.read_bytes()).hexdigest())
   return key,text
  key19,t19=runtime_source('signal_unix.go')
  a19=list(re.finditer(r'(?m)^const[ \t]+preemptMSupported[ \t]*=[ \t]*true[ \t]*$',t19))
  if len(a19)==1:
   t19=t19[:a19[0].start()]+'const preemptMSupported = !(GOOS == "ios" && GOARCH == "arm")'+t19[a19[0].end():]
   note('ASYNC_SIGNAL_SEND=DISABLED_ON_IOS_ARM')
  elif re.search(r'(?m)^const[ \t]+preemptMSupported[ \t]*=[ \t]*false[ \t]*$',t19):
   note('ASYNC_SIGNAL_SEND=ALREADY_DISABLED_IN_EFFECTIVE_SOURCE')
  else:
   need(False,'PREEMPT_SUPPORTED_DECLARATION_UNKNOWN')
  # Preserve cooperative preemption and guard both asynchronous entry points.
  for fn19 in ('preemptM','doSigPreempt'):
   matches19=list(re.finditer(r'(?m)^func[ \t]+'+fn19+r'[ \t]*\([^\n]*\)[ \t]*\{',t19))
   need(len(matches19)==1,'RUNTIME_SIGNAL_FUNCTION_UNKNOWN_'+fn19)
   m19=matches19[0]
   t19=t19[:m19.end()]+'\n\tif !preemptMSupported { return } // cooperative ARM32 only\n'+t19[m19.end():]
   note('SIGNAL_ENTRY_GUARDED='+fn19)
  out19=work/'signal_unix.go';out19.write_text(t19,encoding='utf-8');ov['Replace'][str(key19)]=str(out19)
  note('RUNTIME_OUTPUT='+out19.name+' SHA256='+hashlib.sha256(out19.read_bytes()).hexdigest())
  note('ASYNC_PREEMPT_OFF=SEND_AND_INJECTION_GUARDED; RUNTIME1_UNCHANGED; COOPERATIVE_PREEMPTION_RETAINED; FPSCR_UNCHANGED; GOARM7')
  return ov
def compile_go(proj, cfg, records, folder, module, sdk, conf):
    if not records: raise RuntimeError("No Go sources selected")
    parents={f.parent for f,_ in records}
    if len(parents)!=1 or any(flags for _,flags in records):
        raise RuntimeError("Expected one Go package directory; no per-file flags")
    GO=Path(conf["go"]); GOROOT=Path(conf["goroot"]); LINKER=Path(conf["linker"])
    CC=Path(conf["cc"]); OVERLAY=Path(conf["overlay"])
    if not all(p.is_file() for p in (GO,LINKER,CC,OVERLAY)):
        raise RuntimeError("Existing Go ARMv7 toolchain is unavailable")
    stage=folder/"GoSource";stage.mkdir()
    work=folder/"GoRuntime";work.mkdir()
    for f,_ in records:
        if f.name.endswith("_test.go"):raise RuntimeError("Test source in application target: "+str(f))
        contents=f.read_text(encoding="utf-8")
        if re.search(r"(?m)^\s*//go:embed\b",contents):
            raise RuntimeError("go:embed/module resources not yet mapped: "+str(f))
        shutil.copy2(f,stage/f.name)
    # Runtime overlay uses paths relative to the package.
    original=json.loads(OVERLAY.read_text())
    if not isinstance(original.get("Replace"),dict):raise RuntimeError("Invalid Go runtime overlay")
    mapping={}
    package=Path(conf["root"])
    for key,value in original["Replace"].items():
        rel=Path(key)
        if rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError("Invalid runtime overlay key")
        if not value:
            mapping[str(GOROOT/rel)]=""
            continue
        relative=Path(value)
        if relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError("Invalid runtime overlay source")
        source=package/relative
        if not source.is_file():raise RuntimeError("Go runtime overlay input missing: "+str(source))
        mapping[str(GOROOT/rel)]=str(source)
    if not mapping:raise RuntimeError("No Go runtime mappings in verified overlay")
    asm=Path(mapping.get(str(GOROOT/"src/runtime/asm_arm.s"),str(GOROOT/"src/runtime/asm_arm.s")))
    a=asm.read_text(encoding="utf-8")
    if "TEXT _gonative_ios_arm_start(SB)" not in a or "TEXT _rt0_arm_ios_lib(SB)" not in a:
        raise RuntimeError("Go overlay is missing the deferred ARM startup ABI")
    ov=prepare_runtime_overlay(GOROOT,work,{"Replace":mapping})
    overlay=work/"overlay.json";overlay.write_text(json.dumps(ov,sort_keys=True))
    log("RUNTIME_OVERLAY_COUNT",len(ov["Replace"]))
    # The linker/export hook applies to cgo main packages.
    # It changes only ephemeral files created by the Go compiler, not the SDK/GOROOT.
    hook=work/"toolexec.py"
    hook.write_text(GO_TOOL_HOOK.replace("__LINKER_LITERAL__",repr(str(LINKER))))
    hook.chmod(0o700)
    cc=work/"clang-ios5-armv7-cgo.sh"
    cc_text=CC.read_text(encoding="utf-8")
    for before,after in (("armv7-apple-ios7.0","armv7-apple-ios5.0"),("-miphoneos-version-min=7.0","-miphoneos-version-min=5.0"),("IPHONEOS_DEPLOYMENT_TARGET=7.0","IPHONEOS_DEPLOYMENT_TARGET=5.0")):
        cc_text=cc_text.replace(before,after)
    cc.write_text(cc_text);cc.chmod(0o700)
    env=dict(ENV,GOROOT=str(GOROOT),GOOS="ios",GOARCH="arm",GOARM="7",CGO_ENABLED="1",
             GO111MODULE="off",GOWORK="off",GOENV="off",GOTOOLCHAIN="local",GOPROXY="off",
             GOSUMDB="off",GOFLAGS="",CC=shlex.quote(str(cc)),SDKROOT=str(sdk),
             IPHONEOS_DEPLOYMENT_TARGET="5.0",CGO_CFLAGS="-O2 -miphoneos-version-min=5.0",
             CGO_CPPFLAGS="-I"+shlex.quote(str(next(iter(parents)))),CGO_LDFLAGS="-miphoneos-version-min=5.0")
    archive=folder/("lib"+module+"_go.a")
    cmd=[str(GO),"build","-p",str(min(4,os.cpu_count() or 1)),"-buildmode=c-archive", '-gcflags=all=-shared', '-asmflags=all=-shared', "-trimpath",
         "-toolexec="+shlex.quote(str(hook)),"-overlay="+str(overlay),
         "-ldflags=-w -E _rt0_arm_ios_lib -linkmode=external -extldflags=-miphoneos-version-min=5.0",
         "-o",str(archive),"."]
    log("GO_COMPILE",*[str(f) for f,_ in records])
    log("EXEC",shlex.join(cmd))
    subprocess.run(cmd,cwd=stage,env=env,check=True)
    if not archive.is_file() or not archive.with_suffix(".h").is_file():raise RuntimeError("Go c-archive/header not produced")
    arch=check(["/usr/bin/lipo","-archs",archive],text=True).strip()
    if arch!="armv7":raise RuntimeError("Go archive architecture mismatch: "+arch)
    # The export is needed by the C bootstrap; do not allow unresolved symbols to be ignored.
    nm=check([DEV/"Toolchains/XcodeDefault.xctoolchain/usr/bin/nm","-g",archive],text=True)
    if not re.search(r"(?m)\bT\s+__gonative_ios_arm_start\s*$",nm):
        raise RuntimeError("Go c-archive lacks exported ARM startup")
    log("GO_ARCHIVE_READY",archive,"BYTES",archive.stat().st_size,"ARCH",arch)
    return archive

def main():
    p=argparse.ArgumentParser(description="LegacyGo: compile an offline cgo main package to ARMv7 c-archive")
    p.add_argument("sources",nargs="+",type=Path)
    p.add_argument("--layout",type=Path,default=Path(__file__).resolve().parent/"layout.json")
    p.add_argument("--sdk",required=True,type=Path);p.add_argument("--xcode",default="/Applications/Xcode-13.4.1.app")
    p.add_argument("--output-dir",required=True,type=Path);p.add_argument("--module",required=True)
    a=p.parse_args();configure(a.xcode)
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",a.module):p.error("Invalid module name")
    root,layout=resolve_layout(a.layout)
    conf={k:str(root/layout[k]) for k in ("go","goroot","linker","cc","overlay","root")}
    out=a.output_dir.expanduser().resolve();out.mkdir(parents=True,exist_ok=True)
    work=out/(a.module+"-"+stamp());work.mkdir()
    print(compile_go(Path.cwd()/"Standalone.xcodeproj","Release",
           [(x.expanduser().resolve(),[]) for x in a.sources],work,a.module,a.sdk.expanduser().resolve(),conf))
    shutil.copy2(Path(__file__).resolve().parent/"LegacyGoStartup.c",work/"LegacyGoStartup.c")
if __name__=="__main__":main()
