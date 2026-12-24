#!/bin/bash
# Tous les tests de la 2.0, sans Kodi. Code de sortie non nul au premier échec.
set -euo pipefail
cd "$(dirname "$0")"
for t in test_jaquettes test_v2_installation test_v2_generateur test_v2_listes test_lot0_telechargements test_lot1_transactions \
         test_extensions_facultatives test_v2_telephone test_lot2 test_lot3 test_lot4_signature test_lot4_mises_a_jour test_lot4_distribution; do
  echo "== $t"
  python3 -I "$t.py" 2>&1 | grep -E '^(Ran|OK|FAILED)|^(FAIL|ERROR):'
done
