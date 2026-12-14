# Written, not recorded live

No GPU on the AWS sandbox; the GCP GPU service was torn down. Written from vLLM's own start-up messages for this case (KV cache larger than the memory left after the weights) and Cloud Run's probe message, for a change that raised --max-model-len from 1024 to 32768 on one L4.
