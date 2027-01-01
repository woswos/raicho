FROM nginx:1.30.9-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce

COPY deploy/gateway/nginx.conf /etc/nginx/nginx.conf
USER 10001:10001
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=3 \
    CMD ["nginx", "-t"]
ENTRYPOINT ["nginx", "-g", "daemon off;"]
