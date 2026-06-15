FROM python:3.12-slim

WORKDIR /app 

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY dispatcher.py .

EXPOSE 5000 8000

CMD [ "uvicorn","dispatcher:app","--host", "0.0.0.0", "--port", "5000" ]