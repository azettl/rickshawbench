FROM python:3.12-slim@sha256:cb33f7f771ecec2ef1225cf39b159591a040391bd73e4c01f00fdfc4c47611d2 AS shared
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 HOME=/tmp OPENBLAS_NUM_THREADS=1
RUN apt-get update -qq && apt-get install -y --no-install-recommends \
    chromium-headless-shell=156.0.8078.159-1~deb13u1 ffmpeg=7:7.1.6-0+deb13u1 \
    && rm -rf /var/lib/apt/lists/*
COPY node_modules/three/build/three.module.js node_modules/three/build/three.core.js node_modules/three/LICENSE node_modules/three/package.json /opt/three/
COPY node_modules/three/examples/jsm/loaders/GLTFLoader.js /opt/three/loaders/
COPY node_modules/three/examples/jsm/utils/BufferGeometryUtils.js /opt/three/utils/
RUN python -c "import json; assert json.load(open('/opt/three/package.json'))['version']=='0.188.0'"
WORKDIR /work
ENTRYPOINT ["python","-I","/opt/runner/tool.py"]

FROM shared AS modeling
RUN apt-get update -qq && apt-get install -y --no-install-recommends blender=4.3.2+dfsg-2 python3-numpy \
    && rm -rf /var/lib/apt/lists/*

FROM shared AS threejs
COPY node_modules/three/examples/jsm/utils/SkeletonUtils.js /opt/three/utils/
COPY runner/tools/ /opt/runner/
USER 65534:65534

FROM modeling AS blender
RUN test "$(dpkg-query -W -f='${Version}' python3-numpy)" = "1:2.2.4+ds-1"
COPY node_modules/three/examples/jsm/utils/SkeletonUtils.js /opt/three/utils/
COPY runner/tools/ /opt/runner/
USER 65534:65534
