# Grader image for `lv-cable-sizing`: python 3.12 and the pinned toolchain of the task's image, with the judge
# transport under runtime/.
# Build context: tests/.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates coreutils file jq poppler-utils unzip zip \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir openpyxl==3.1.5 python-docx==1.2.0 PyMuPDF==1.28.2 reportlab==5.0.1 numpy==2.5.2 scipy==1.18.1 ezdxf==1.4.4 CoolProp==8.0.0 pdfplumber==0.11.10 xlrd==2.0.2 Pillow==12.3.0

COPY grading/ /grader/
COPY runtime/ /grader/runtime/
WORKDIR /grader
RUN chmod 0755 runtime/.venv/bin/python
# the grader runs as `grader`, which may write only its judge cache; test.sh and verify.py run as root
RUN chmod -R a+rX /grader
RUN useradd --system --no-create-home --shell /usr/sbin/nologin grader \
    && mkdir -p /grader/logs && chown grader /grader/logs
COPY test.sh verify.py paper_score.py /tests/
RUN chmod -R a+rX /tests
WORKDIR /tests
