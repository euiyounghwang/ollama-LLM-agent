# Python Offline Installation
<i>Python Offline Installation

- ldd --version on Linux
  - pip download 실행 시 --only-binary=:all:이나 특정 --platform 옵션을 지정하면 pip는 .whl 파일만 찾으려 하기 때문에 해당 버전을 찾지 못해 오류를 뱉습니다.
  - pip download --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 -r ./requirements.txt --python-version 3.11 --no-deps -d ./offline_packages
  - pip install --no-index --find-links=./offline_packages -r requirements.txt
  - pip download --platform manylinux2014_x86_64 pillow==11.1.0 --python-version 3.11 -d ./offline_packages (pip download --platform manylinux2014_x86_64 --no-deps pillow==11.1.0 --python-version 3.11 -d ./offline_packages)
  - pip install ./pillow....whl --no-deps


- using Docker
  - docker run -it --rm python:3.11-slim bash
  - pip install --trusted-host pypi.org --trusted-host pypi.python.org --trusted-host files.pythonhosted.org --upgrade pip
  - pip install --trusted-host pypi.org --trusted-host pypi.python.org --trusted-host files.pythonhosted.org uv
  - export UV_INSECURE_HOST="pypi.org files.pythonhosted.org"
  - uv add open-webui
  - docker cp focused_nightingale:/ES/.venv/lib/python3.11/site-packages/. ./offline_packages
  - export HF_HUB_DISABLE_SSL_VERIFICATION=1
  - open-webui serve