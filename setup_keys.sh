#!/bin/bash
# setup_keys.sh — Generates RSA keys + AES key and injects them into .env
# Run once: bash setup_keys.sh

set -e

echo "🔑 Generating RSA 2048-bit key pair..."
openssl genrsa -out private.pem 2048 2>/dev/null
openssl rsa -in private.pem -pubout -out public.pem 2>/dev/null

# Convert PEM to single-line with \n separators
PRIVATE_KEY=$(awk 'NF {printf "%s\\n", $0}' private.pem)
PUBLIC_KEY=$(awk 'NF {printf "%s\\n", $0}' public.pem)

echo "🔐 Generating AES-256 PHI encryption key..."
PHI_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")

echo "📝 Injecting keys into .env..."

# Replace placeholders in .env
sed -i.bak "s|PASTE_YOUR_PRIVATE_KEY_HERE|${PRIVATE_KEY}|g" .env
sed -i.bak "s|PASTE_YOUR_PUBLIC_KEY_HERE|${PUBLIC_KEY}|g" .env
sed -i.bak "s|PASTE_YOUR_64_CHAR_HEX_KEY_HERE|${PHI_KEY}|g" .env

rm -f .env.bak

echo ""
echo "✅ Keys injected successfully!"
echo "   Private key: private.pem"
echo "   Public key:  public.pem"
echo "   PHI key:     ${PHI_KEY:0:8}... (stored in .env)"
echo ""
echo "⚠️  Add private.pem and public.pem to .gitignore — never commit them!"
