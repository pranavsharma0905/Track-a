# Records the commit for GET /version. .git stays out of the final image, and a
# copy of the project without .git still builds.
FROM python:3.10 AS version
COPY .git* /gitdir/
RUN git --git-dir=/gitdir rev-parse HEAD > /git_sha 2>/dev/null || echo unknown > /git_sha

FROM python:3.10-slim
# Bill age depends on today's date, which must be the date in India.
ENV PYTHONUNBUFFERED=1 TZ=Asia/Kolkata
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Named one by one so that .git is left out.
COPY policy.md ./
COPY backend backend
COPY data data
COPY database database
COPY frontend frontend
COPY scripts scripts
COPY --from=version /git_sha .

RUN useradd --no-create-home app
USER app
EXPOSE 8000

# load_data.py creates and fills the database on first start, then does nothing.
CMD ["sh", "-c", "export GIT_SHA=$(cat git_sha) && python scripts/load_data.py && exec uvicorn backend.main:app --host 0.0.0.0 --port 8000"]
