#!/bin/sh
envsubst < ${PROJECT_ROOT}/conf/dnsmasq.conf.tpl > ${DNSMASQ_CONF:-/etc/dnsmasq.conf}
