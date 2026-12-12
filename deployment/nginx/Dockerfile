FROM nginx:stable-alpine

RUN rm -f /etc/nginx/conf.d/default.conf

COPY snippets/ /etc/nginx/snippets/
COPY studentabroad.conf /etc/nginx/conf.d/studentabroad.conf
COPY html/ /usr/share/nginx/html/studentabroad/
