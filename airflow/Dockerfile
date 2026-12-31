FROM apache/airflow:3.4.1-python3.12

USER root
RUN mkdir -p /opt/elt /opt/project/data && chown -R airflow:0 /opt/elt /opt/project
USER airflow

# A separate virtualenv: Airflow and dbt pin conflicting versions of shared libraries.
COPY --chown=airflow:0 pyproject.toml /opt/project/
COPY --chown=airflow:0 src /opt/project/src
COPY --chown=airflow:0 dbt /opt/project/dbt
RUN python -m venv /opt/elt \
 && /opt/elt/bin/pip install --no-cache-dir -e "/opt/project[dbt,bigquery]"

COPY --chown=airflow:0 airflow/dags /opt/airflow/dags
