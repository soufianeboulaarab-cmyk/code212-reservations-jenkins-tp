package ma.uca.code212;

import java.time.LocalDateTime;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class ServiceReservationsTest {
    private final ServiceReservations service = new ServiceReservations();
    private final LocalDateTime debut = LocalDateTime.of(2026, 12, 15, 9, 0);

    @Test
    void reservationValideApparaitDansLaListe() {
        var reservation = service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertEquals(1, service.lister().size());
        assertEquals(reservation, service.lister().get(0));
    }

    @Test
    void chevauchementPourLeMemeMaterielEstRefuse() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertThrows(IllegalStateException.class, () ->
            service.reserver("CAM-01", "Equipe B", debut.plusMinutes(30), debut.plusHours(2)));
    }

    @Test
    void creneauxAdjacentsSontAutorises() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        service.reserver("CAM-01", "Equipe B", debut.plusHours(1), debut.plusHours(2));
        assertEquals(2, service.lister().size());
    }

    @Test
    void materielsDistinctsPeuventEtreReservesEnMemeTemps() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        service.reserver("VR-01", "Equipe B", debut, debut.plusHours(1));
        assertEquals(2, service.lister().size());
    }

    @Test
    void annulerLibereLeCreneau() {
        var reservation = service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertTrue(service.annuler(reservation.id()));
        assertFalse(service.annuler(reservation.id()));
        assertDoesNotThrow(() -> service.reserver("CAM-01", "Equipe B", debut, debut.plusHours(1)));
    }

    @Test
    void lesMaterielsDisponiblesSontTriesEtExcluentCeuxQuiSontOccupes() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertEquals(java.util.List.of("3D-01", "VR-01"),
            service.materielsDisponibles(debut.plusMinutes(15), debut.plusMinutes(45)));
    }

    @Test
    void laDisponibiliteRespecteLesBornesDuCreneau() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertFalse(service.estDisponible("CAM-01", debut, debut.plusHours(1)));
        assertTrue(service.estDisponible("CAM-01", debut.plusHours(1), debut.plusHours(2)));
        assertTrue(service.estDisponible("CAM-01", debut.minusHours(1), debut));
        assertTrue(service.estDisponible("VR-01", debut, debut.plusHours(1)));
    }

    @Test
    void laDisponibiliteValideLeMaterielEtLeCreneau() {
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible(null, debut, debut.plusHours(1)));
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible("ABSENT", debut, debut.plusHours(1)));
        assertThrows(IllegalArgumentException.class, () -> service.estDisponible("CAM-01", null, debut));
        assertThrows(IllegalArgumentException.class, () -> service.materielsDisponibles(debut, null));
        assertThrows(IllegalArgumentException.class, () -> service.materielsDisponibles(debut, debut));
    }

    @Test
    void leFiltreExclutLesAutresMateriels() {
        var camera = service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        service.reserver("VR-01", "Equipe B", debut, debut.plusHours(1));
        assertEquals(java.util.List.of(camera), service.listerParMateriel("CAM-01"));
    }

    @Test
    void leFiltrePeutRetournerUneListeVide() {
        service.reserver("CAM-01", "Equipe A", debut, debut.plusHours(1));
        assertTrue(service.listerParMateriel("VR-01").isEmpty());
    }

    @Test
    void refuseUnMaterielInconnu() {
        assertThrows(IllegalArgumentException.class, () ->
            service.reserver("INCONNU", "Equipe A", debut, debut.plusHours(1)));
    }

    @Test
    void refuseUnCreneauSansDuree() {
        assertThrows(IllegalArgumentException.class, () ->
            service.reserver("CAM-01", "Equipe A", debut, debut));
    }

    @Test
    void refuseUnDemandeurVide() {
        assertThrows(IllegalArgumentException.class, () ->
            service.reserver("CAM-01", " ", debut, debut.plusHours(1)));
    }
}
