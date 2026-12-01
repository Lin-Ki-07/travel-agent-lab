"""Run the exact platform-independent Android TLS class on Java 21."""
from pathlib import Path
import subprocess, os, shutil
import tempfile
import unittest
from server.tls_identity import create_identity


class AndroidTlsTests(unittest.TestCase):
    def test_confirmed_certificate_and_wrong_fingerprint(self):
        source = Path(__file__).resolve().parents[2] / 'mobile/android/app/src/main/java/lab/travelagent/mobile/PinnedTls.java'
        javac = shutil.which('javac')
        java = Path(os.environ['JAVA_HOME'])/'bin' if os.environ.get('JAVA_HOME') else Path(javac).parent if javac else None
        if java is None: self.skipTest('Java 21 required; set JAVA_HOME')
        suffix = '.exe' if os.name == 'nt' else ''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cert, _, fingerprint = create_identity(root / 'identity')
            harness = root / 'PinCheck.java'
            harness.write_text('''package lab.travelagent.mobile;
import java.nio.file.*;
public class PinCheck {
 public static void main(String[] args) throws Exception {
  String pem=Files.readString(Path.of(args[0]));
  if(PinnedTls.create(pem,args[1])==null) throw new AssertionError();
  try { PinnedTls.create(pem,"00".repeat(32)); throw new AssertionError("Wrong pin accepted"); }
  catch(SecurityException expected) {}
  try { PinnedTls.create(pem+pem,args[1]); throw new AssertionError("Multiple certificates accepted"); }
  catch(IllegalArgumentException expected) {}
 }
}''', encoding='utf-8')
            # Set-Content may emit a BOM; compile a byte-identical source body without that marker.
            copy = root / 'PinnedTls.java'
            copy.write_text(source.read_text(encoding='utf-8-sig'), encoding='utf-8')
            subprocess.run([str(java/('javac'+suffix)), '-d', str(root), str(copy), str(harness)], check=True, capture_output=True)
            subprocess.run([str(java/('java'+suffix)), '-cp', str(root), 'lab.travelagent.mobile.PinCheck', str(cert), fingerprint],
                           check=True, capture_output=True, timeout=15)


if __name__ == '__main__':
    unittest.main()
