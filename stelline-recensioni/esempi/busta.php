<?php
/**
 * ESEMPIO a parte: il plugin non carica questo file.
 *
 * La "busta chiusa": un dato che il browser deve portarci indietro senza
 * poterlo leggere né modificare (un prezzo riservato, un id interno).
 * Se il browser può leggerlo e basta che non lo cambi, è sufficiente una
 * firma (hash_hmac). Se il browser non ne ha bisogno, tenetelo sul server.
 */
defined( 'ABSPATH' ) || exit;

function stelline_chiave_busta(): string {
	// Chiave di 32 byte ricavata dai segreti di wp-config.php: non finisce nel
	// codice né su GitHub. Se cambiate i salt, le buste già in giro non si
	// aprono più, quindi va bene per dati di passaggio e non per archiviare.
	return hash_hmac( 'sha256', 'stelline_busta_v1', wp_salt( 'auth' ), true );
}

function stelline_chiudi_busta( array $dati, int $durata = HOUR_IN_SECONDS ): string {
	// Dentro mettiamo anche a chi è destinata e quando scade: cifrare non
	// impedisce di rispedire la stessa busta il mese prossimo.
	$dentro = wp_json_encode(
		array(
			'dati'   => $dati,
			'utente' => get_current_user_id(),
			'scade'  => time() + $durata,
		)
	);
	// Un nonce CRITTOGRAFICO nuovo ogni volta (non c'entra con quello di
	// WordPress): riusarlo con la stessa chiave rompe la cifratura.
	$nonce = random_bytes( SODIUM_CRYPTO_SECRETBOX_NONCEBYTES );

	return bin2hex( $nonce . sodium_crypto_secretbox( $dentro, $nonce, stelline_chiave_busta() ) );
}

function stelline_apri_busta( string $busta ): ?array {
	// Controlliamo il formato prima, perché hex2bin protesta con un warning.
	if ( strlen( $busta ) % 2 || ! ctype_xdigit( $busta ) ) {
		return null;
	}
	$grezzo = hex2bin( $busta );
	$taglio = SODIUM_CRYPTO_SECRETBOX_NONCEBYTES;
	if ( strlen( $grezzo ) <= $taglio + SODIUM_CRYPTO_SECRETBOX_MACBYTES ) {
		return null;
	}
	// secretbox cifra E firma: se cambia anche un solo bit restituisce false.
	$dentro = sodium_crypto_secretbox_open( substr( $grezzo, $taglio ), substr( $grezzo, 0, $taglio ), stelline_chiave_busta() );
	if ( false === $dentro ) {
		return null;
	}
	$busta = json_decode( $dentro, true );
	if ( $busta['scade'] < time() || get_current_user_id() !== $busta['utente'] ) {
		return null;
	}

	return $busta['dati'];
}
