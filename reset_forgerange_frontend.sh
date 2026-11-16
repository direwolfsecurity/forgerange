#!/bin/bash
set -e

# === CONFIG ===
FRONTEND_DIR="/opt/forgerange/frontend"
BASE44_ZIP="/home/sadmin/base44.zip"
API_URL="${NEXT_PUBLIC_API_BASE_URL:?set NEXT_PUBLIC_API_BASE_URL to the backend URL}"

echo "🚧 Resetting ForgeRange Frontend Environment..."

# 1️⃣ Remove any previous build or stale Tailwind setup
sudo rm -rf "$FRONTEND_DIR"
mkdir -p "$FRONTEND_DIR"
cd "$FRONTEND_DIR"

# 2️⃣ Extract new Base44 export
unzip -oq "$BASE44_ZIP" -d "$FRONTEND_DIR"

# 3️⃣ Rename all .txt → .tsx
echo "🔄 Converting .txt files to .tsx..."
find "$FRONTEND_DIR" -type f -name "*.txt" | while read f; do
  newname="${f%.txt}.tsx"
  mv "$f" "$newname"
done

# 4️⃣ Ensure app directory exists (Next.js App Router)
mkdir -p "$FRONTEND_DIR/app"
mv "$FRONTEND_DIR"/*.tsx "$FRONTEND_DIR/app/" 2>/dev/null || true

# 5️⃣ Initialize package.json & install dependencies
echo "📦 Initializing Next.js environment..."
npm init -y >/dev/null

npm install next@14 react@18 react-dom@18 typescript@5.4 \
  tailwindcss@3.4 postcss autoprefixer \
  @tanstack/react-query axios lucide-react framer-motion \
  class-variance-authority tailwind-variants @radix-ui/react-icons

# 6️⃣ Generate Tailwind and PostCSS configs
npx tailwindcss init -p

# 7️⃣ Create Tailwind base config
cat > "$FRONTEND_DIR/tailwind.config.js" <<'EOF'
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {},
  },
  plugins: [],
}
EOF

# 8️⃣ Create basic globals.css
mkdir -p "$FRONTEND_DIR/app"
cat > "$FRONTEND_DIR/app/globals.css" <<'EOF'
@tailwind base;
@tailwind components;
@tailwind utilities;

body {
  @apply bg-gray-950 text-gray-100;
}
EOF

# 9️⃣ Create Next config
cat > "$FRONTEND_DIR/next.config.js" <<'EOF'
/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  experimental: { appDir: true }
};
module.exports = nextConfig;
EOF

# 🔟 Add TypeScript baseline
npx tsc --init --jsx react-jsx --esModuleInterop --moduleResolution node --target ES2020

# 1️⃣1️⃣ Create env.local for FastAPI backend
cat > "$FRONTEND_DIR/.env.local" <<EOF
NEXT_PUBLIC_API_URL=$API_URL
NEXT_PUBLIC_APP_NAME=ForgeRange
EOF

# 1️⃣2️⃣ Create lib/api.ts helper
mkdir -p "$FRONTEND_DIR/lib"
cat > "$FRONTEND_DIR/lib/api.ts" <<'EOF'
import axios from "axios";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: `${API_URL}/api/v1`,
  headers: { "Content-Type": "application/json" },
});

export const setAuthToken = (token?: string) => {
  if (token) api.defaults.headers.common["Authorization"] = `Bearer ${token}`;
  else delete api.defaults.headers.common["Authorization"];
};
EOF

# ✅ Done
echo "✅ ForgeRange Base44 frontend scaffold ready."
echo "Next steps:"
echo "  cd $FRONTEND_DIR"
echo "  npm run dev"
echo ""
echo "App will start at: http://localhost:3000"
echo "Connected to API: $API_URL"

