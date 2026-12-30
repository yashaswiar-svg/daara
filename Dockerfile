FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DHAAGA_DATA=/data

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY studio ./studio
COPY samples ./samples
COPY frontend/build ./frontend/build
COPY launch.py ./

EXPOSE 8000

CMD ["python", "launch.py"]
