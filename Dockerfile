# Use Python 3.9 slim image for smaller size
FROM python:3.9-slim

# Install ffmpeg and required font packages
RUN apt-get update && apt-get install -y \
    ffmpeg \
    fonts-vazirmatn \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose the port
EXPOSE 5002

# Run the application
CMD ["python", "app.py"]

