FROM node:22-alpine AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/package.json
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
ARG PUBLIC_ORIGIN=http://localhost:8080
ARG API_INTERNAL_URL=http://api:8000
ARG S3_INTERNAL_URL=http://rustfs:9000
ENV NEXT_TELEMETRY_DISABLED=1
ENV PUBLIC_ORIGIN=${PUBLIC_ORIGIN}
ENV API_INTERNAL_URL=${API_INTERNAL_URL}
ENV S3_INTERNAL_URL=${S3_INTERNAL_URL}
COPY --from=dependencies /app/node_modules ./node_modules
COPY package.json package-lock.json ./
COPY apps/web ./apps/web
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
RUN addgroup -S app && adduser -S -G app -u 10001 app
COPY --from=build /app/apps/web/.next/standalone ./
COPY --from=build /app/apps/web/.next/static ./apps/web/.next/static
COPY --from=build /app/apps/web/public ./apps/web/public
USER app
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
