"""Package only pure Python test tooling for the sealed, offline guest."""

import io
import sysconfig
import zipfile
from pathlib import Path

from factory.sandbox.docker import Unsafe


def bundle() -> bytes:
    root = Path(sysconfig.get_path("purelib"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(zipfile.ZipInfo("py.py"), (root / "py.py").read_bytes())
        for package in ("pytest", "_pytest", "iniconfig", "pluggy", "packaging", "pygments"):
            for path in sorted((root / package).rglob("*.py")):
                name = path.relative_to(root).as_posix()
                if name.startswith("pygments/lexers/") and path.name not in (
                    "__init__.py",
                    "_mapping.py",
                    "python.py",
                    "diff.py",
                    "_python_builtins.py",
                ):
                    continue
                if path.resolve() != path:
                    raise Unsafe
                archive.writestr(
                    zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED
                )
    return buf.getvalue()


RUNNER = "1c570a39fee2921308590ecf30fda38ea4c7faf297ff6aace50c1f99b5022ae3"
UPDATED = "b7cfdad73cb29ee4193b147c233a73ad94b857c7c10d088f63c516a748d9b8fd"


def suite() -> str:
    return f"""
test_bytes=os.pread(test_fd,4096,0)
require(hashlib.sha256(test_bytes).hexdigest()=={UPDATED!r})
require(hashlib.sha256(os.pread(tool_fd,1100000,0)).hexdigest()=={RUNNER!r})
sys.path.insert(0,"/proc/self/fd/"+str(tool_fd))
os.chdir("/scratch")
os.environ["TMPDIR"]="/scratch"
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"
from types import ModuleType
from contextlib import redirect_stdout,redirect_stderr
import pytest
module=ModuleType("app.services.audio_validation")
module.__dict__.update(ns)
sys.modules[module.__name__]=module
Path("test_audio_validation.py").write_bytes(test_bytes)
class Results:
 def __init__(self):
  self.passed=0
  self.failed=[]
 def pytest_runtest_logreport(self,report):
  if report.when=="call":
   if report.passed:self.passed+=1
   if report.failed:self.failed.append(report.nodeid)
results=Results()
with open(os.devnull,"w") as sink,redirect_stdout(sink),redirect_stderr(sink):
 code=pytest.main(["-p","no:cacheprovider","--assert=plain","-q",
                   "test_audio_validation.py"],plugins=[results])
require(code in (0,1) and len(results.failed)==failed and results.passed+failed==12)
require(all("Audio/WAV" in x or "AUDIO/MPEG" in x for x in results.failed))
"""
