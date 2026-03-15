from dotenv import load_dotenv
import os
load_dotenv()
print (os.getenv("FORGERANGE_FERNET_KEY"))
