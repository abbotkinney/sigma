import os
def integer(name, default):
    try: return max(1, int(os.getenv(name, str(default))))
    except ValueError: return default
DB_PATH=os.getenv("SIGMA_DB_PATH","./sigma.db")
MAX_HANDOFFS=integer("SIGMA_MAX_HANDOFFS",4)
MAX_ROUNDS=integer("SIGMA_MAX_ROUNDS",3)
TIMEOUT=integer("SIGMA_TASK_TIMEOUT_SECONDS",180)
MAX_TOOL_CALLS=integer("SIGMA_MAX_TOOL_CALLS",8)
def agent_config(role):
    p="SIGMA_"+role.upper()
    return {"role":role,"provider":os.getenv(p+"_PROVIDER","test"),"model":os.getenv(p+"_MODEL",""),"base_url":os.getenv(p+"_BASE_URL","https://api.openai.com/v1"),"api_key_env":os.getenv(p+"_API_KEY_ENV",p+"_API_KEY")}
