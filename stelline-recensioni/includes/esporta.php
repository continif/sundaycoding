<?php
/**
 * Lo scarico delle recensioni in CSV, per chi modera i commenti.
 * Dentro ci sono nomi ed email: è il file che non deve uscire.
 */
defined( 'ABSPATH' ) || exit;

// Il permesso sta in una costante perché serve in due punti (la pagina e il
// download): se fossero scritti a mano, prima o poi divergono.
const STELLINE_PERMESSO = 'moderate_comments';

add_action( 'admin_menu', 'stelline_menu' );

// Solo admin_post_, mai admin_post_nopriv_: gli ospiti qui non hanno niente da fare.
add_action( 'admin_post_stelline_esporta', 'stelline_esporta' );

function stelline_menu(): void {
	add_comments_page( 'Recensioni', 'Recensioni', STELLINE_PERMESSO, 'stelline', 'stelline_pagina' );
}

function stelline_pagina(): void {
	?>
	<div class="wrap">
		<h1>Recensioni</h1>
		<p>Il file contiene nomi ed email dei lettori: trattatelo di conseguenza.</p>
		<form method="post" action="<?php echo esc_url( admin_url( 'admin-post.php' ) ); ?>">
			<input type="hidden" name="action" value="stelline_esporta">
			<?php wp_nonce_field( 'stelline_esporta' ); ?>
			<?php submit_button( 'Scarica il CSV' ); ?>
		</form>
	</div>
	<?php
}

function stelline_esporta(): void {
	// Aver nascosto la voce di menu NON protegge il download: l'indirizzo di
	// admin-post.php lo conoscono tutti. Il permesso si ricontrolla qui.
	if ( ! current_user_can( STELLINE_PERMESSO ) ) {
		wp_die( 'Non avete il permesso di scaricare le recensioni.', 'Vietato', array( 'response' => 403 ) );
	}
	check_admin_referer( 'stelline_esporta' );

	$recensioni = get_comments(
		array(
			'meta_key' => STELLINE_META,
			'status'   => 'all',
			'orderby'  => 'comment_date_gmt',
		)
	);

	// Il CSV va dritto al browser e non tocca mai il disco. Un file in
	// wp-content/uploads lo scarica chiunque ne indovini il nome.
	nocache_headers();
	header( 'Content-Type: text/csv; charset=utf-8' );
	header( 'Content-Disposition: attachment; filename="recensioni.csv"' );
	header( 'X-Content-Type-Options: nosniff' );

	$uscita = fopen( 'php://output', 'w' );
	stelline_riga_csv( $uscita, array( 'data', 'articolo', 'autore', 'email', 'voto', 'stato', 'testo' ) );
	foreach ( $recensioni as $r ) {
		stelline_riga_csv(
			$uscita,
			array(
				$r->comment_date,
				get_the_title( (int) $r->comment_post_ID ),
				$r->comment_author,
				$r->comment_author_email,
				get_comment_meta( (int) $r->comment_ID, STELLINE_META, true ),
				'1' === $r->comment_approved ? 'approvata' : 'in attesa',
				$r->comment_content,
			)
		);
	}
	fclose( $uscita );
	exit; // Senza exit WordPress può accodare altro HTML in fondo al file.
}

function stelline_riga_csv( $uscita, array $campi ): void {
	// Un commento che inizia con "=" per il foglio di calcolo è una formula.
	// L'apostrofo davanti la fa tornare testo.
	$campi = array_map(
		static fn( $c ) => preg_match( '/^[=+\-@\t\r]/', (string) $c ) ? "'" . $c : (string) $c,
		$campi
	);
	// L'ultimo parametro vuoto spegne l'escape storico di PHP con la barra
	// rovesciata, che non fa parte del formato CSV.
	fputcsv( $uscita, $campi, ';', '"', '' );
}
