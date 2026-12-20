FROM python:3.10-slim-bookworm

# ---------------------------------------------------------------------------
# System dependencies
#   openjdk-17-jre-headless  — Audiveris runtime
#   poppler-utils            — pdf2image (pdftoppm)
#   fluidsynth               — MIDI → WAV synthesis
#   fluid-soundfont-gm       — FluidR3_GM.sf2 choral-capable GM soundfont
#   ffmpeg                   — WAV → MP3 encoding
#   libgl1 + libglib2.0-0    — OpenCV headless runtime
# ---------------------------------------------------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless \
        poppler-utils \
        fluidsynth \
        fluid-soundfont-gm \
        ffmpeg \
        libgl1 \
        libglib2.0-0 \
        wget \
        unzip \
    && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# ---------------------------------------------------------------------------
# Audiveris self-hosted OMR engine
# As of 5.10.x, releases ship OS-specific installers instead of a generic zip.
# We install the Ubuntu .deb (jpackage bundle, self-contained runtime).
# NB: the base image is Debian bookworm, so we use the ubuntu22.04 build whose
# Depends are pre-"t64" (libasound2, not libasound2t64) and thus installable on
# bookworm. The ubuntu24.04 build requires t64 packages absent from bookworm.
# Override AUDIVERIS_VERSION or AUDIVERIS_URL at build time if needed.
# ---------------------------------------------------------------------------
ARG AUDIVERIS_VERSION=5.10.2
ARG AUDIVERIS_DEB=Audiveris-${AUDIVERIS_VERSION}-ubuntu22.04-x86_64.deb
ARG AUDIVERIS_URL=https://github.com/Audiveris/audiveris/releases/download/${AUDIVERIS_VERSION}/${AUDIVERIS_DEB}

# The package's postinst registers a desktop menu entry (xdg-desktop-menu),
# which fails in a headless image. Since Audiveris is used purely via its CLI
# here, we install the declared runtime libs explicitly and unpack the app
# payload with `dpkg-deb -x` (no maintainer scripts) into /opt/audiveris.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libasound2 libbsd0 libmd0 libx11-6 libxau6 libxcb1 libxdmcp6 \
        libxext6 libxi6 libxrender1 libxtst6 xdg-utils zlib1g \
    && wget -q "${AUDIVERIS_URL}" -O /tmp/audiveris.deb \
    && dpkg-deb -x /tmp/audiveris.deb / \
    && rm -rf /var/lib/apt/lists/* /tmp/audiveris.deb \
    && BIN="$(find /opt -type f -path '*/bin/Audiveris' | head -n1)" \
    && test -n "${BIN}" \
    && chmod +x "${BIN}" \
    && mkdir -p /opt/audiveris/bin \
    && { [ "${BIN}" = /opt/audiveris/bin/Audiveris ] || ln -sf "${BIN}" /opt/audiveris/bin/Audiveris; }

# Audiveris ships asking Java for up to 8 GB. The app gives every page an
# engine of its own and runs several at once; the largest page the app sends
# reads in a 1 GB heap, and the cap stops a long score from taking the memory of
# everything else on the machine.
RUN CFG="$(find /opt -type f -name Audiveris.cfg | head -n1)" \
    && test -n "${CFG}" \
    && sed -i 's/^java-options=-Xmx.*/java-options=-Xmx1G/' "${CFG}" \
    && grep -qx 'java-options=-Xmx1G' "${CFG}"

# ---------------------------------------------------------------------------
# OCR data for Audiveris
# Without it Audiveris cannot tell lyrics from music: it reads stray letters as
# dynamics ("p", "f", "mf"), which then change the playback volume, and the
# words never reach the score. It needs the legacy-engine model from the main
# tessdata repository; Debian's tesseract-ocr-eng package ships the LSTM-only
# model, which Audiveris rejects.
# ---------------------------------------------------------------------------
ARG TESSDATA_URL=https://github.com/tesseract-ocr/tessdata/raw/4.1.0/eng.traineddata
RUN mkdir -p /opt/tessdata \
    && wget -q "${TESSDATA_URL}" -O /opt/tessdata/eng.traineddata
ENV TESSDATA_PREFIX=/opt/tessdata

# ---------------------------------------------------------------------------
# Fonts for the sol-fa sheets (PDF). DejaVu has the Twi letters that song
# titles use, which the fonts built into PDF lack.
# ---------------------------------------------------------------------------
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# Python application
# ---------------------------------------------------------------------------
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ---------------------------------------------------------------------------
# Piano sound
# The soundfont MuseScore plays with by default (MIT licensed). Its grand piano
# is what the piano practice tracks are rendered from; the sung tracks stay on
# FluidR3_GM. It sits after the Python packages so adding it did not rebuild
# them.
# ---------------------------------------------------------------------------
RUN apt-get update \
    && apt-get install -y --no-install-recommends musescore-general-soundfont-small \
    && rm -rf /var/lib/apt/lists/*

COPY app/ ./app/

# ---------------------------------------------------------------------------
# Runtime defaults (overridden by env_file in docker-compose)
# ---------------------------------------------------------------------------
ENV DATA_DIR=/data \
    PUBLIC_BASE_URL=http://localhost \
    AUDIVERIS_CMD=/opt/audiveris/bin/Audiveris \
    SOUNDFONT_PATH=/usr/share/sounds/sf2/FluidR3_GM.sf2 \
    PIANO_SOUNDFONT_PATH=/usr/share/sounds/sf3/MuseScore_General_Lite.sf3 \
    FLUIDSYNTH_CMD=fluidsynth \
    FFMPEG_CMD=ffmpeg \
    OMR_CONFIDENCE_THRESHOLD=0.5 \
    OMR_MANUAL_THRESHOLD=0.4 \
    STORAGE_BACKEND=local \
    USE_CELERY=true \
    CELERY_BROKER_URL=redis://redis:6379/0 \
    CELERY_RESULT_BACKEND=redis://redis:6379/1

VOLUME ["/data"]
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
