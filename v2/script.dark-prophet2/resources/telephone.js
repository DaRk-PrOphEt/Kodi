// Chiffrement de la saisie sur le téléphone, avant tout envoi (page servie en HTTP sur le réseau local).
// La clé est dans le fragment de l'adresse (#...), que le navigateur n'envoie jamais au serveur.
// WebCrypto (crypto.subtle) n'existe pas hors HTTPS : SHA-256 et HMAC sont écrits ici ; seul le tirage
// aléatoire vient du navigateur (crypto.getRandomValues, disponible en HTTP). Construction : clés de
// chiffrement et de signature dérivées de la clé principale (HMAC), flux SHA-256(cle || nonce || compteur),
// puis HMAC-SHA256 sur version || jeton || nonce || texte chiffré (chiffrer puis signer).
var DP = (function () {
  var K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];

  function sha256(m) {   // m : Uint8Array ; renvoie Uint8Array(32)
    var l = m.length, n = ((l + 9 + 63) >> 6) << 6, b = new Uint8Array(n), w = new Uint32Array(64);
    var h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    b.set(m); b[l] = 0x80;
    var bits = l * 8;
    b[n - 4] = (bits >>> 24) & 255; b[n - 3] = (bits >>> 16) & 255; b[n - 2] = (bits >>> 8) & 255; b[n - 1] = bits & 255;
    b[n - 5] = Math.floor(l / 0x20000000) & 255;
    for (var o = 0; o < n; o += 64) {
      for (var i = 0; i < 16; i++) w[i] = (b[o + 4 * i] << 24) | (b[o + 4 * i + 1] << 16) | (b[o + 4 * i + 2] << 8) | b[o + 4 * i + 3];
      for (i = 16; i < 64; i++) {
        var x = w[i - 15], y = w[i - 2];
        var s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
        var s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      var a = h[0], c = h[1], d = h[2], e = h[3], f = h[4], g = h[5], k = h[6], z = h[7];
      for (i = 0; i < 64; i++) {
        var S1 = ((f >>> 6) | (f << 26)) ^ ((f >>> 11) | (f << 21)) ^ ((f >>> 25) | (f << 7));
        var t1 = (z + S1 + ((f & g) ^ (~f & k)) + K[i] + w[i]) | 0;
        var S0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
        var t2 = (S0 + ((a & c) ^ (a & d) ^ (c & d))) | 0;
        z = k; k = g; g = f; f = (e + t1) | 0; e = d; d = c; c = a; a = (t1 + t2) | 0;
      }
      h[0] = (h[0] + a) | 0; h[1] = (h[1] + c) | 0; h[2] = (h[2] + d) | 0; h[3] = (h[3] + e) | 0;
      h[4] = (h[4] + f) | 0; h[5] = (h[5] + g) | 0; h[6] = (h[6] + k) | 0; h[7] = (h[7] + z) | 0;
    }
    var r = new Uint8Array(32);
    for (i = 0; i < 8; i++) { r[4 * i] = h[i] >>> 24; r[4 * i + 1] = (h[i] >>> 16) & 255; r[4 * i + 2] = (h[i] >>> 8) & 255; r[4 * i + 3] = h[i] & 255; }
    return r;
  }

  function concat() {
    var n = 0, i;
    for (i = 0; i < arguments.length; i++) n += arguments[i].length;
    var r = new Uint8Array(n), o = 0;
    for (i = 0; i < arguments.length; i++) { r.set(arguments[i], o); o += arguments[i].length; }
    return r;
  }

  function hmac(cle, m) {
    if (cle.length > 64) cle = sha256(cle);
    var k = new Uint8Array(64), ip = new Uint8Array(64), op = new Uint8Array(64);
    k.set(cle);
    for (var i = 0; i < 64; i++) { ip[i] = k[i] ^ 0x36; op[i] = k[i] ^ 0x5c; }
    return sha256(concat(op, sha256(concat(ip, m))));
  }

  function utf8(t) { return new TextEncoder().encode(t); }

  function b64(o) { var s = ''; for (var i = 0; i < o.length; i++) s += String.fromCharCode(o[i]); return btoa(s); }

  function deb64(t) {
    t = t.replace(/-/g, '+').replace(/_/g, '/'); while (t.length % 4) t += '=';
    var s = atob(t), o = new Uint8Array(s.length);
    for (var i = 0; i < s.length; i++) o[i] = s.charCodeAt(i);
    return o;
  }

  // texte : chaîne JSON ; taille : longueur fixe après bourrage (masque la longueur des mots de passe).
  function chiffrer(cleB64, jeton, texte, taille, nonce) {
    var cle = deb64(cleB64), clair = utf8(texte);
    if (clair.length > taille) throw new Error('saisie trop longue');
    var bloc = new Uint8Array(taille); bloc.fill(32); bloc.set(clair);
    var kc = hmac(cle, utf8('dp2-chiffrement')), ks = hmac(cle, utf8('dp2-signature'));
    var chiffre = new Uint8Array(taille);
    for (var i = 0; i * 32 < taille; i++) {
      var flux = sha256(concat(kc, nonce, new Uint8Array([i >>> 24, (i >>> 16) & 255, (i >>> 8) & 255, i & 255])));
      for (var j = 0; j < 32 && i * 32 + j < taille; j++) chiffre[i * 32 + j] = bloc[i * 32 + j] ^ flux[j];
    }
    var signe = hmac(ks, concat(utf8('v1|' + jeton + '|'), nonce, chiffre));
    return { v: 1, n: b64(nonce), c: b64(chiffre), t: b64(signe) };
  }

  return { sha256: sha256, hmac: hmac, chiffrer: chiffrer, deb64: deb64, b64: b64 };
})();
if (typeof module !== 'undefined') module.exports = DP;
