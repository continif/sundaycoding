<?php
/**
 * Tutto quello che ENTRA: la chiamata ad admin-ajax.php.
 */
defined( 'ABSPATH' ) || exit;

// Solo wp_ajax_, cioè solo utenti collegati. La versione wp_ajax_nopriv_
// manca APPOSTA: registrarla vorrebbe dire far votare chiunque, quante volte
// vuole, e per gli ospiti il nonce è uguale per tutti.
add_action( 'wp_ajax_stelline_invia', 'stelline_invia' );

function stelline_invia(): void {
	// 1. Da dove arriva la richiesta? L'id serve subito, perché fa parte del nonce.
	$post_id = isset( $_POST['post_id'] ) ? absint( wp_unslash( $_POST['post_id'] ) ) : 0;

	// Il terzo parametro a false evita il "-1" secco di WordPress: con la
	// cache o la scheda aperta da ieri il nonce scade, e chi ha scritto dieci
	// righe di commento merita di sapere cosa fare.
	if ( ! check_ajax_referer( 'stelline_invia_' . $post_id, 'nonce', false ) ) {
		stelline_errore( 'La pagina è scaduta: copiate il testo, ricaricate e riprovate.', 403 );
	}

	// 2. Chi la manda può farlo? Il nonce NON risponde a questa domanda.
	if ( 'post' !== get_post_type( $post_id ) || ! current_user_can( 'read_post', $post_id ) ) {
		stelline_errore( 'Non potete recensire questo contenuto.', 403 );
	}

	// 3. Il voto si VALIDA, non si aggiusta. absint( '-5' ) fa 5: una
	// richiesta sballata diventerebbe un voto pieno.
	$voto = filter_var(
		wp_unslash( $_POST['voto'] ?? '' ),
		FILTER_VALIDATE_INT,
		array( 'options' => array( 'min_range' => 1, 'max_range' => 5 ) )
	);
	if ( false === $voto ) {
		stelline_errore( 'Il voto va da 1 a 5.', 400 );
	}

	// 4. Il testo si PULISCE. Prima wp_unslash, perché WordPress aggiunge le
	// barre a tutto $_POST; poi la versione "textarea", che tiene gli a capo.
	$testo     = sanitize_textarea_field( wp_unslash( $_POST['testo'] ?? '' ) );
	$lunghezza = mb_strlen( $testo ); // mb_: "è" è un carattere, non due byte.
	if ( $lunghezza < STELLINE_TESTO_MIN || $lunghezza > STELLINE_TESTO_MAX ) {
		stelline_errore( sprintf( 'Il commento va da %d a %d caratteri.', STELLINE_TESTO_MIN, STELLINE_TESTO_MAX ), 400 );
	}

	// 5. Una recensione a testa per articolo.
	if ( stelline_ha_gia_recensito( $post_id, get_current_user_id() ) ) {
		stelline_errore( 'Avete già recensito questo articolo.', 409 );
	}

	// 6. Il salvataggio lo fa WordPress. Questa funzione controlla commenti
	// chiusi, bozze, articoli con password, doppioni, invii a raffica e
	// moderazione. L'autore lo prende dalla sessione, non dal form.
	$commento = wp_handle_comment_submission(
		array(
			'comment_post_ID' => $post_id,
			'comment'         => $testo,
		)
	);
	if ( is_wp_error( $commento ) ) {
		$messaggio = wp_strip_all_tags( $commento->get_error_message() );
		stelline_errore( $messaggio ? $messaggio : 'Recensione non accettata.', 400 );
	}

	add_comment_meta( (int) $commento->comment_ID, STELLINE_META, $voto, true );

	wp_send_json_success(
		array(
			'messaggio' => '1' === $commento->comment_approved
				? 'Grazie, la recensione è online.'
				: 'Grazie, la recensione è in attesa di approvazione.',
		)
	);
}

function stelline_errore( string $messaggio, int $stato ): void {
	// wp_send_json_error chiude anche l'esecuzione: dopo un errore non si
	// continua per sbaglio con il salvataggio.
	wp_send_json_error( array( 'messaggio' => $messaggio ), $stato );
}
