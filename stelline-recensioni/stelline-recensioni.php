<?php
/**
 * Plugin Name:       Stelline Recensioni
 * Description:       Stelline (da 1 a 5) e commento per recensire un articolo. Plugin didattico di Sunday Coding.
 * Version:           1.0.0
 * Requires at least: 6.4
 * Requires PHP:      8.0
 * Author:            Francesco Contini
 * License:           GPL-2.0-or-later
 *
 * ATTENZIONE: è codice per studiare e fare prove, non per la produzione.
 */

// Se qualcuno richiama questo file direttamente via URL, WordPress non è
// caricato e ABSPATH non esiste: usciamo prima di fare qualsiasi cosa.
defined( 'ABSPATH' ) || exit;

const STELLINE_VERSIONE = '1.0.0';

// L'underscore iniziale rende il meta "protetto": non compare tra i campi
// personalizzati che si modificano a mano dalla bacheca.
const STELLINE_META = '_stelline_voto';

const STELLINE_TESTO_MIN = 10;
const STELLINE_TESTO_MAX = 2000;

require_once __DIR__ . '/includes/vista.php';
require_once __DIR__ . '/includes/invio.php';
require_once __DIR__ . '/includes/esporta.php';
