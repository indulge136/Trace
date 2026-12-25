FROM registry-1.docker.io/library/node:22.13.0-alpine3.21 AS build
WORKDIR /workspace
ARG NPM_REGISTRY=https://registry.npmjs.org
ENV npm_config_registry=$NPM_REGISTRY
RUN npm install -g pnpm@10.17.0 --fetch-retries=4 --fetch-retry-mintimeout=3000
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY packages/web/package.json packages/web/
RUN --mount=type=cache,target=/pnpm/store pnpm install --store-dir /pnpm/store --frozen-lockfile --filter @trace/web
COPY packages/web/ packages/web/
COPY packages/contracts/ packages/contracts/
RUN pnpm build

FROM registry-1.docker.io/library/nginx:1.28-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /workspace/packages/web/dist/ /usr/share/nginx/html/
