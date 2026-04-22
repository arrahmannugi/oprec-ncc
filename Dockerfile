FROM golang:1.22-alpine AS builder

WORKDIR /src

COPY go.mod ./
COPY main.go ./

RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/healthservice .

FROM alpine:3.20

ENV PORT=8080

WORKDIR /app

COPY --from=builder /out/healthservice /app/healthservice

RUN addgroup -S app && adduser -S app -G app

USER app

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 CMD wget -qO- http://127.0.0.1:${PORT}/health >/dev/null || exit 1

ENTRYPOINT ["/app/healthservice"]