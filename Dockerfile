FROM public.ecr.aws/lambda/python:3.13
COPY requirements.txt .
RUN pip install --no-cache-dir -q -r requirements.txt && rm requirements.txt
COPY servico/ ${LAMBDA_TASK_ROOT}/servico/
COPY modelo/ ${LAMBDA_TASK_ROOT}/modelo/
CMD ["servico.api.handler"]
