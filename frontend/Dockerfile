# Production web server: the built SPA and the static website served by Caddy, which also
# terminates HTTPS and proxies /api and /accounts to the backend. See Caddyfile.
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv/app
COPY --from=build /app/dist-site /srv/site
