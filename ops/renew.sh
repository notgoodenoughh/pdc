#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
root="$HOME/pdc"
cd "$root/acme"
domain=pdc.pero-web.ru
mode=${1:-production}
case "$mode" in
  staging) endpoint=https://acme-staging-v02.api.letsencrypt.org/directory
           resolvers=1.1.1.1:53,8.8.8.8:53 ;;
  production) endpoint=https://acme-v02.api.letsencrypt.org/directory
              resolvers=208.67.222.222:53,208.67.220.220:53 ;;
  *) exit 2 ;;
esac
test -s token
export DESEC_TOKEN="$(cat token)"
# После тестового выпуска кэш может хранить старый TXT до часа.
export DESEC_TTL=3600 DESEC_PROPAGATION_TIMEOUT=4200 DESEC_POLLING_INTERVAL=15
lego run --accept-tos --account-id pdc --server "$endpoint" --path "$PWD/$mode" \
    --domains "$domain" --dns desec --dns.resolvers "$resolvers" </dev/null
unset DESEC_TOKEN
cert="$mode/certificates/$domain.crt"
key="$mode/certificates/$domain.key"
test -s "$cert" && test -s "$key" || exit 1
openssl x509 -in "$cert" -checkend 86400 -noout
openssl x509 -in "$cert" -noout -dates
if [ "$mode" = staging ]; then exit 0; fi
openssl verify -purpose sslserver -verify_hostname "$domain" -untrusted "$cert" "$cert"
conf="$root/current/gateway.conf"
grep -Fq "$root/acme/enabled/*.conf" "$conf"
version=$(sha256sum "$cert" | cut -d' ' -f1)
mkdir -p "pairs/$version"
cp "$cert" "pairs/$version/fullchain.pem"
cp "$key" "pairs/$version/privkey.pem"
previous=$(readlink live || true)
if [ "$previous" = "pairs/$version" ] && [ -f enabled/domain.conf ] && [ "$(cat loaded 2>/dev/null || true)" = "$version" ]; then exit 0; fi
ln -sfn "pairs/$version" next
mv -Tf next live
sed "s|@ROOT@|$root|g" domain.conf > pending
mv pending enabled/domain.conf
if nginx -t -p "$root/" -c "$conf" && nginx -p "$root/" -c "$conf" -s reload; then
    echo "$version" > loaded
else
    if [ -n "$previous" ]; then
        ln -sfn "$previous" next
        mv -Tf next live
    else
        mv enabled/domain.conf rejected
    fi
    exit 1
fi
