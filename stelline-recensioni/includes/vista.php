<?php
/**
 * Tutto quello che ESCE: media, form e stelline nei commenti.
 * Regola del file: l'escape si fa sulla riga che stampa, mai prima.
 */
defined( 'ABSPATH' ) || exit;

add_action( 'wp_enqueue_scripts', 'stelline_carica_assets' );
add_filter( 'the_content', 'stelline_aggiungi_al_contenuto' );

// Priorità 40: dopo i filtri di WordPress sul testo del commento (l'ultimo è
// a 31), così il nostro HTML non viene rimaneggiato da wpautop e compagnia.
add_filter( 'comment_text', 'stelline_nel_commento', 40, 2 );

function stelline_carica_assets(): void {
	// Solo negli articoli: altrove sarebbero byte sprecati.
	if ( ! is_singular( 'post' ) ) {
		return;
	}
	$base = plugin_dir_url( __DIR__ ) . 'assets/';
	wp_enqueue_style( 'stelline', $base . 'stelline.css', array(), STELLINE_VERSIONE );
	wp_enqueue_script( 'stelline', $base . 'stelline.js', array(), STELLINE_VERSIONE, array( 'strategy' => 'defer' ) );
}

/**
 * Media e numero di recensioni approvate di un articolo.
 */
function stelline_media( int $post_id ): array {
	global $wpdb;

	// Il calcolo lo fa il database, così non carichiamo in PHP mille commenti
	// per ottenere due numeri. I valori passano SEMPRE da prepare(), anche
	// quando "tanto è un intero": domani qualcuno cambia la firma della
	// funzione e la query resta sicura lo stesso.
	$riga = $wpdb->get_row(
		$wpdb->prepare(
			"SELECT COUNT(*) AS quante, AVG(CAST(m.meta_value AS UNSIGNED)) AS media
			   FROM {$wpdb->comments} c
			   JOIN {$wpdb->commentmeta} m ON m.comment_id = c.comment_ID
			  WHERE c.comment_post_ID = %d
			    AND c.comment_approved = '1'
			    AND m.meta_key = %s",
			$post_id,
			STELLINE_META
		)
	);

	return array(
		'quante' => (int) ( $riga->quante ?? 0 ),
		'media'  => (float) ( $riga->media ?? 0 ),
	);
}

/**
 * L'utente ha già recensito questo articolo? Contano anche quelle in moderazione.
 */
function stelline_ha_gia_recensito( int $post_id, int $user_id ): bool {
	return (int) get_comments(
		array(
			'post_id'  => $post_id,
			'user_id'  => $user_id,
			'meta_key' => STELLINE_META,
			'status'   => 'all', // approvate + in attesa
			'count'    => true,
		)
	) > 0;
}

function stelline_html( int $voto ): string {
	// Il voto arriva dal nostro database, ma il database non è una fonte
	// fidata: può averlo scritto un altro plugin. Lo riportiamo tra 0 e 5.
	$voto = max( 0, min( 5, $voto ) );

	return sprintf(
		'<span class="stelline-voto" role="img" aria-label="%s">%s</span>',
		esc_attr( sprintf( '%d stelline su 5', $voto ) ), // dentro un attributo: esc_attr
		esc_html( str_repeat( '★', $voto ) . str_repeat( '☆', 5 - $voto ) ) // dentro un tag: esc_html
	);
}

function stelline_nel_commento( $testo, $commento = null ) {
	if ( ! $commento instanceof WP_Comment ) {
		return $testo;
	}
	$voto = (int) get_comment_meta( (int) $commento->comment_ID, STELLINE_META, true );

	return $voto ? stelline_html( $voto ) . $testo : $testo;
}

function stelline_aggiungi_al_contenuto( $contenuto ) {
	// the_content gira anche in riassunti, feed e widget: il form ci serve
	// una volta sola, nella pagina dell'articolo.
	if ( ! is_singular( 'post' ) || ! in_the_loop() || ! is_main_query() || post_password_required() ) {
		return $contenuto;
	}

	return $contenuto . stelline_riquadro( get_the_ID() );
}

function stelline_riquadro( int $post_id ): string {
	$dati = stelline_media( $post_id );

	ob_start();
	?>
	<section class="stelline-riquadro">
		<h2>Recensioni</h2>
		<?php if ( $dati['quante'] ) : ?>
			<p>
				<?php echo stelline_html( (int) round( $dati['media'] ) ); // HTML già protetto dalla funzione. ?>
				<?php echo esc_html( sprintf( '%s su 5, recensioni: %d', number_format_i18n( $dati['media'], 1 ), $dati['quante'] ) ); ?>
			</p>
		<?php else : ?>
			<p>Ancora nessuna recensione.</p>
		<?php endif; ?>

		<?php if ( ! comments_open( $post_id ) ) : ?>
			<p>Le recensioni sono chiuse.</p>
		<?php elseif ( ! is_user_logged_in() ) : ?>
			<p><a href="<?php echo esc_url( wp_login_url( get_permalink( $post_id ) ) ); ?>">Entrate</a> per lasciare una recensione.</p>
		<?php elseif ( stelline_ha_gia_recensito( $post_id, get_current_user_id() ) ) : ?>
			<p>Avete già recensito questo articolo.</p>
		<?php else : ?>
			<form class="stelline-form" method="post" action="<?php echo esc_url( admin_url( 'admin-ajax.php' ) ); ?>">
				<input type="hidden" name="action" value="stelline_invia">
				<input type="hidden" name="post_id" value="<?php echo esc_attr( $post_id ); ?>">
				<?php
				// L'azione contiene l'id dell'articolo: il gettone dell'articolo 10
				// non vale per l'articolo 11. Più è specifico, meno serve a chi lo ruba.
				wp_nonce_field( 'stelline_invia_' . $post_id, 'nonce', false );
				?>
				<fieldset class="stelline-scelta">
					<legend>Il vostro voto</legend>
					<?php for ( $i = 5; $i >= 1; $i-- ) : // Al contrario: il CSS le rigira e colora quelle "prima". ?>
						<input type="radio" required name="voto" id="stelline-<?php echo esc_attr( $i ); ?>" value="<?php echo esc_attr( $i ); ?>">
						<label for="stelline-<?php echo esc_attr( $i ); ?>" title="<?php echo esc_attr( $i . ' su 5' ); ?>"><span class="screen-reader-text"><?php echo esc_html( $i . ' su 5' ); ?></span></label>
					<?php endfor; ?>
				</fieldset>
				<p>
					<label for="stelline-testo">Il vostro commento</label>
					<?php // minlength e maxlength sono una cortesia per chi scrive: il controllo vero sta sul server. ?>
					<textarea id="stelline-testo" name="testo" rows="4" required minlength="<?php echo esc_attr( STELLINE_TESTO_MIN ); ?>" maxlength="<?php echo esc_attr( STELLINE_TESTO_MAX ); ?>"></textarea>
				</p>
				<button type="submit">Invia la recensione</button>
				<p class="stelline-esito" role="status"></p>
			</form>
		<?php endif; ?>
	</section>
	<?php
	return ob_get_clean();
}
