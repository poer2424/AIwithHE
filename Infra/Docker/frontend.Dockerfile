FROM --platform=linux/amd64 node:20-alpine AS build
WORKDIR /app
COPY Frontend/package*.json .
RUN npm ci
COPY Frontend/ .
RUN npm run build && \
    cp node_modules/node-seal/dist/seal_throws.wasm dist/assets/seal_throws.wasm

FROM --platform=linux/amd64 nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY Infra/Docker/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80