"""
Autorização OAuth2 do Google Calendar.
Execute localmente antes do deploy no Railway.

Uso: python setup_google_auth.py
"""
import os
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from loguru import logger

SCOPES = ["https://www.googleapis.com/auth/calendar"]

def main():
    creds_file = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    token_file = os.getenv("GOOGLE_TOKEN_FILE", "token.json")

    if not os.path.exists(creds_file):
        print(f"❌ {creds_file} não encontrado.")
        print("   1. Acesse: https://console.cloud.google.com/")
        print("   2. Crie um projeto e ative a Google Calendar API")
        print("   3. Crie credenciais OAuth2 (tipo: Aplicativo de desktop)")
        print(f"   4. Baixe o JSON e salve como {creds_file}")
        return

    flow = InstalledAppFlow.from_client_secrets_file(creds_file, SCOPES)
    creds = flow.run_local_server(port=0)

    with open(token_file, "w") as f:
        f.write(creds.to_json())

    print(f"✅ {token_file} gerado com sucesso!")
    print()
    print("Para usar no Railway, converta para base64:")
    print(f"   base64 {token_file} | tr -d '\\n'")
    print()
    print("Cole o resultado na variável GOOGLE_TOKEN_BASE64 no Railway.")

if __name__ == "__main__":
    main()
