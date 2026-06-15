# 1. Use an official lightweight Python base layer
FROM python:3.10-slim

# 2. Set the working space inside the container
WORKDIR /app

# 3. Copy the library requirement checklist
COPY requirements.txt .

# 4. Install dependencies cleanly (using the headless OpenCV package)
RUN pip install --no-cache-dir -r requirements.txt

# 5. Copy your client.py script into the container workspace
COPY client.py .

# 6. Streamlit naturally broadcasts on port 8501
EXPOSE 8501

# 7. Command to execute Streamlit natively on container boot
CMD ["streamlit", "run", "client.py", "--server.port=8501", "--server.address=0.0.0.0"]