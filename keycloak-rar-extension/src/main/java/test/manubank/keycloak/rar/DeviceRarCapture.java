package test.manubank.keycloak.rar;

/**
 * [026] CAPTURA del {@code authorization_details} del Device Authorization Request — LA PIEZA DE RIESGO.
 *
 * <p>Problema (research R1): el endpoint estándar {@code /protocol/openid-connect/auth/device} de Keycloak
 * <b>descarta</b> el parámetro {@code authorization_details}, y Keycloak NO expone un punto de extensión
 * limpio para ese endpoint. El objetivo es preservar ese valor y dejarlo como nota de sesión
 * ({@link PaymentAuthorizationDetailsMapper#NOTE_RAR}) para que el mapper lo emita en el token.</p>
 *
 * <p><b>Vías candidatas (todas con límites; elegir/iterar en vivo):</b></p>
 * <ol>
 *   <li><b>Fork del device endpoint</b>: sustituir {@code OAuth2DeviceAuthorizationEndpoint} para leer el
 *       param y guardarlo en el {@code OAuth2DeviceCodeModel}/sesión. Es lo más directo y robusto, pero
 *       es intrusivo (depende de internals de la versión de Keycloak) y hay que mantenerlo por versión.</li>
 *   <li><b>RealmResourceProvider</b> (endpoint custom bajo {@code /realms/{r}/{provider}/...}): NO puede
 *       reclamar la ruta estándar que usa el MCP; obligaría a cambiar la URL del cliente (rompe FR-006).</li>
 *   <li><b>AuthenticatorProvider</b> en el flujo del device verification: corre DESPUÉS del descarte del
 *       param; no tiene acceso al {@code authorization_details} original.</li>
 * </ol>
 *
 * <p>⚠️ SCAFFOLD: esta clase documenta el enfoque; la implementación real (probablemente la vía 1) debe
 * hacerse y validarse contra un Keycloak 26.8 real. Mientras no exista, la nota de sesión no se puebla y el
 * mapper no emite el claim ⇒ el banco rechaza la captura (fail-closed), que es el comportamiento seguro.</p>
 */
public final class DeviceRarCapture {

    private DeviceRarCapture() {
    }

    // TODO [026/vivo]: implementar la captura (vía 1 recomendada) y poblar la nota NOTE_RAR con el
    // authorization_details crudo asociado al device_code/sesión. Ver README y research.md R1.
}
