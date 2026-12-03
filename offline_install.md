# Python Offline Installation
<i>Python Offline Installation

- ldd --version on Linux
  - pip download 실행 시 --only-binary=:all:이나 특정 --platform 옵션을 지정하면 pip는 .whl 파일만 찾으려 하기 때문에 해당 버전을 찾지 못해 오류를 뱉습니다.
  - pip download --platform manylinux_2_28_x86_64  --platform manylinux_2_17_x86_64  --platform manylinux2014_x86_64 -r ./requirements.txt --python-version 3.11 --no-deps -d ./offline_packages (- pip download --platform manylinux2014_x86_64  --only-binary=:all: --no-binary=:none: -r ./requirements.txt --python-version 3.11 -d ./offline_packages)
  - pip install --no-index --find-links=./offline_packages -r requirements.txt
  - pip download --platform manylinux2014_x86_64 pillow==11.1.0 --python-version 3.11 -d ./offline_packages (pip download --platform manylinux2014_x86_64 --no-deps pillow==11.1.0 --python-version 3.11 -d ./offline_packages)
  - pip install ./pillow....whl --no-deps