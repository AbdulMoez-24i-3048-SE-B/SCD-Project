#!/bin/sh
# Writes the runtime API address into config.js, so one image works in every environment.
set -eu
: "${API_URL:?API_URL must be set}"
printf 'window.__CONFIG__ = { API_URL: "%s" };\n' "$API_URL" > /usr/share/nginx/html/config.js
exec nginx -g 'daemon off;'
