#!/bin/sh

openssl req -new -newkey rsa:2048 -days 365 -nodes -x509 \
    -subj "/C=CN/ST=Beijing/L=Beijing/O=MyOrg/OU=MyUnit/CN=dzsms.gwm.com.cn" \
    -addext "subjectAltName=DNS:dzsms.gwm.com.cn,DNS:hzsms.gwm.com.cn,DNS:ottupdate.api.mgtv.com,DNS:mgtv.com,DNS:*.mgtv.com,DNS:nunaios.com,DNS:*.nunaios.com" \
    -keyout /etc/nginx/ssl/server.key \
    -out /etc/nginx/ssl/server.crt
