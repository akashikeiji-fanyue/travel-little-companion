FROM python:3.13-slim
WORKDIR /app
COPY requirements-mcp.txt .
RUN pip install --no-cache-dir -r requirements-mcp.txt
COPY . .
# 存档放在挂载的磁盘上，重新部署不会动它
ENV LITTLE_COMPANION_SAVE=/data/pet_state.json
EXPOSE 8080
CMD ["python", "mcp_server.py", "--http", "--host", "0.0.0.0", "--port", "8080"]
