FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5051
ENV HOST=0.0.0.0 PORT=5051
CMD ["python", "app.py"]
