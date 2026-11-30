# Static build, served by nginx. nginx also forwards /api to the backend.

# --- Build: compile the app to static files in /app/dist -----------------------
FROM node:24-alpine AS build
WORKDIR /app
RUN corepack enable

# Dependencies first. This layer is rebuilt only when the lockfile changes.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

# The generated API client (src/api) is committed, so this build needs
# nothing from the backend.
COPY . .
RUN pnpm run build

# --- Run: nginx with the static files ------------------------------------------
FROM nginx:stable-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
