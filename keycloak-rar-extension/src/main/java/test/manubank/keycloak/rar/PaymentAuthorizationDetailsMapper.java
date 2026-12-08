package test.manubank.keycloak.rar;

import java.util.ArrayList;
import java.util.List;

import org.keycloak.models.ClientSessionContext;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.ProtocolMapperModel;
import org.keycloak.models.UserSessionModel;
import org.keycloak.protocol.oidc.mappers.AbstractOIDCProtocolMapper;
import org.keycloak.protocol.oidc.mappers.OIDCAccessTokenMapper;
import org.keycloak.protocol.oidc.mappers.OIDCAttributeMapperHelper;
import org.keycloak.protocol.oidc.mappers.OIDCIDTokenMapper;
import org.keycloak.provider.ProviderConfigProperty;
import org.keycloak.representations.IDToken;
import org.keycloak.util.JsonSerialization;

/**
 * [026] Protocol mapper que emite el claim {@code authorization_details} (RFC 9396 / RAR) en el token del
 * step-up de pago, con la forma {@code payment_initiation} que el MCP reverifica (binding, SEC-015/[020]).
 *
 * <p>El valor se toma de una NOTA de sesión ({@link #NOTE_RAR}) que debió ser poblada por la captura del
 * device request ({@link DeviceRarCapture}) — Keycloak descarta {@code authorization_details} en el device
 * endpoint de serie (research R1), por eso NO se lee del request aquí sino de la nota preservada.</p>
 *
 * <p>⚠️ SCAFFOLD NO VALIDADO. La parte frágil es la CAPTURA (ver {@link DeviceRarCapture}); este mapper
 * asume que la nota existe.</p>
 */
public class PaymentAuthorizationDetailsMapper extends AbstractOIDCProtocolMapper
        implements OIDCAccessTokenMapper, OIDCIDTokenMapper {

    public static final String PROVIDER_ID = "payment-authorization-details";
    /** Nota de sesión donde la captura deja el authorization_details crudo (JSON array string). */
    public static final String NOTE_RAR = "authorization_details_raw";
    private static final String CLAIM = "authorization_details";

    private static final List<ProviderConfigProperty> CONFIG = new ArrayList<>();

    @Override
    public String getId() {
        return PROVIDER_ID;
    }

    @Override
    public String getDisplayType() {
        return "Payment Authorization Details (RAR)";
    }

    @Override
    public String getDisplayCategory() {
        return TOKEN_MAPPER_CATEGORY;
    }

    @Override
    public String getHelpText() {
        return "[026] Emite el claim authorization_details (RFC 9396) del step-up de pago, tomado de la "
                + "nota de sesión poblada por la captura del device request.";
    }

    @Override
    public List<ProviderConfigProperty> getConfigProperties() {
        return CONFIG;
    }

    @Override
    protected void setClaim(IDToken token, ProtocolMapperModel mappingModel, UserSessionModel userSession,
                            KeycloakSession keycloakSession, ClientSessionContext clientSessionCtx) {
        // El authorization_details crudo lo dejó la captura como nota de sesión (ver DeviceRarCapture).
        String crudo = userSession.getNote(NOTE_RAR);
        if (crudo == null || crudo.isBlank()) {
            // Fail-closed del lado del banco: si no hay detalle, binding.py rechazará la captura.
            return;
        }
        try {
            // Se re-emite tal cual (array de objetos) para que binding.py lo compare contra el intento.
            Object detalles = JsonSerialization.readValue(crudo, List.class);
            OIDCAttributeMapperHelper.mapClaim(token, mappingModel, detalles);
            // Nota: usamos un claim de nombre fijo (authorization_details); el config del mapper lo fija.
        } catch (Exception e) {
            // No emitir claim malformado: mejor ausente (fail-closed) que inválido.
        }
    }
}
