#!/usr/bin/env bash
# Chiude le porte 80/443 a tutti tranne che a Cloudflare. Prima scarica gli elenchi ufficiali in ips-v4.txt / ips-v6.txt.
# Attenzione: i test diretti sull'IP del server smettono di funzionare.
set -euo pipefail
iptables -N CF_ONLY
while read -r r; do iptables -A CF_ONLY -s "$r" -j RETURN; done < ips-v4.txt
iptables -A CF_ONLY -j DROP
iptables -I INPUT -p tcp -m multiport --dports 80,443 -j CF_ONLY
# Lo stesso con ip6tables e ips-v6.txt.
