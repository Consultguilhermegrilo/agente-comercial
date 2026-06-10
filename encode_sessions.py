"""
Converte arquivos de sessão (cookies JSON) e token Google para base64.
Cole os valores gerados nas variáveis de ambiente do Railway.

Uso: python encode_sessions.py
"""
import base64
import os


def encode_file(filepath: str, env_var: str) -> None:
    if not os.path.exists(filepath):
        print(f"⚠️  {filepath} não encontrado — pulando")
        return

    with open(filepath, "rb") as f:
        content = f.read()

    encoded = base64.b64encode(content).decode("utf-8")
    print(f"\n# ── {filepath} ──────────────────────────────")
    print(f"{env_var}={encoded}")


def main():
    print("=" * 60)
    print("Variáveis de ambiente para o Railway")
    print("Copie e cole no painel Railway → Variables")
    print("=" * 60)

    encode_file("instagram_session.json", "INSTAGRAM_SESSION_BASE64")
    encode_file("linkedin_session.json", "LINKEDIN_SESSION_BASE64")
    encode_file("w1nner_session.json", "W1NNER_SESSION_BASE64")
    encode_file("token.json", "GOOGLE_TOKEN_BASE64")

    print("\n" + "=" * 60)
    print("Pronto! Cole os valores acima nas variáveis do Railway.")


if __name__ == "__main__":
    main()
