FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
VOLUME ["/app/data"]
# Stop with SIGINT, which the bot answers by closing its database and exiting at
# once. A container's first process ignores Docker's usual SIGTERM, so Docker would
# wait 10 seconds and then kill the bot with its database still open.
STOPSIGNAL SIGINT
CMD ["python", "main.py"]
