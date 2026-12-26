# The locked box the AI's code runs in. Only the pinned image below and these four packages.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
COPY requirements.txt /box/requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: --no-deps --require-hashes -r /box/requirements.txt
COPY harness.py /box/harness.py
# Few threads, so numpy does not use up the process limit.
ENV OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
# The box ends itself, also if the program that started it is gone. `timeout` is process 1, so
# nothing inside can stop it. The eval passes its own limit in place of this command.
ENTRYPOINT ["timeout", "-s", "KILL"]
CMD ["150", "python", "-I", "/box/harness.py"]
