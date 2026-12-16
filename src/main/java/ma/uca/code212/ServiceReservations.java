package ma.uca.code212;

import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public final class ServiceReservations {
    private final Map<String, String> catalogue = Map.of(
        "CAM-01", "Caméra", "VR-01", "Casque VR", "3D-01", "Imprimante 3D"
    );
    private final List<Reservation> reservations = new ArrayList<>();
    private long prochainId = 1;

    public Map<String, String> catalogue() {
        return catalogue;
    }

    public synchronized Reservation reserver(String code, String demandeur,
                                              LocalDateTime debut, LocalDateTime fin) {
        if (code == null || !catalogue.containsKey(code)) {
            throw new IllegalArgumentException("Matériel inconnu");
        }

        var nouvelle = new Reservation(prochainId, code, demandeur, debut, fin);
        if (reservations.stream().anyMatch(nouvelle::chevauche)) {
            throw new IllegalStateException("Créneau déjà occupé");
        }

        reservations.add(nouvelle);
        prochainId++;
        return nouvelle;
    }

    public synchronized boolean annuler(long id) {
        return reservations.removeIf(reservation -> reservation.id() == id);
    }

    public synchronized List<String> materielsDisponibles(LocalDateTime debut, LocalDateTime fin) {
        verifierCreneau(debut, fin);
        var disponibles = new ArrayList<String>();
        for (String code : catalogue.keySet()) {
            if (estLibre(code, debut, fin)) {
                disponibles.add(code);
            }
        }
        disponibles.sort(String::compareTo);
        return List.copyOf(disponibles);
    }

    public synchronized boolean estDisponible(String code, LocalDateTime debut, LocalDateTime fin) {
        if (code == null || !catalogue.containsKey(code)) {
            throw new IllegalArgumentException("Matériel inconnu");
        }
        verifierCreneau(debut, fin);
        return estLibre(code, debut, fin);
    }

    private void verifierCreneau(LocalDateTime debut, LocalDateTime fin) {
        if (debut == null || fin == null || !debut.isBefore(fin)) {
            throw new IllegalArgumentException("Créneau invalide");
        }
    }

    private boolean estLibre(String code, LocalDateTime debut, LocalDateTime fin) {
        for (Reservation reservation : reservations) {
            if (code.equals(reservation.materiel())
                    && debut.isBefore(reservation.fin())
                    && reservation.debut().isBefore(fin)) {
                return false;
            }
        }
        return true;
    }

    public synchronized List<Reservation> listerParMateriel(String code) {
        return reservations.stream()
            .filter(reservation -> reservation.materiel().equals(code))
            .toList();
    }

    public synchronized List<Reservation> lister() {
        return List.copyOf(reservations);
    }
}
