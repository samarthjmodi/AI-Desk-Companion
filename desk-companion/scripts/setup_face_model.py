"""Install the public SFace comparison model, never any camera images."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / 'data' / 'models' / 'sface.onnx'
SHA256 = '0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79'
URL = 'https://huggingface.co/opencv/face_recognition_sface/resolve/main/face_recognition_sface_2021dec.onnx'


def install():
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    if DESTINATION.exists() and hashlib.sha256(DESTINATION.read_bytes()).hexdigest() == SHA256:
        print('Face comparison model already installed.')
        return
    with tempfile.TemporaryDirectory(dir=DESTINATION.parent) as directory:
        temporary = Path(directory) / 'sface.onnx'
        subprocess.run([
            'curl', '--fail', '--silent', '--show-error', '--location',
            '--proto', '=https', '--max-time', '120', '--max-filesize', '41943040',
            '--output', str(temporary), URL,
        ], check=True)
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != SHA256:
            raise RuntimeError('Face model checksum did not match; model was not installed.')
        temporary.replace(DESTINATION)
    print('Installed verified local face comparison model (37 MB).')


if __name__ == '__main__':
    install()
