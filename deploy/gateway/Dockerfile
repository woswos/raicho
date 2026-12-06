FROM nginx:1.30.8-alpine@sha256:8eb04fe3b385090e9aa02961f77398ad09b6bf33ab07f6669a5bb7acce22c0d3

COPY deploy/gateway/nginx.conf /etc/nginx/nginx.conf
USER 10001:10001
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=3 \
    CMD ["nginx", "-t"]
ENTRYPOINT ["nginx", "-g", "daemon off;"]
