from ai_service.suricata_features import build_suricata_features


def test_suricata_flow_maps_to_deployable_features() -> None:
    event = {
        "timestamp": "2026-01-01T00:00:10+00:00",
        "dest_port": 443,
        "flow": {
            "pkts_toserver": 5,
            "pkts_toclient": 4,
            "bytes_toserver": 500,
            "bytes_toclient": 300,
            "start": "2026-01-01T00:00:08+00:00",
            "end": "2026-01-01T00:00:10+00:00",
        },
    }
    features = build_suricata_features(event)
    assert features["Destination Port"] == 443
    assert features["Flow Duration"] == 2_000_000
    assert features["Total Fwd Packets"] == 5
    assert features["Flow Bytes/s"] == 400
    assert features["Flow Packets/s"] == 4.5


def test_wazuh_wrapped_suricata_event_is_supported() -> None:
    features = build_suricata_features(
        {
            "rule": {"groups": ["suricata"]},
            "data": {
                "dest_port": 53,
                "flow": {
                    "age": 1,
                    "pkts_toserver": 1,
                    "pkts_toclient": 1,
                    "bytes_toserver": 60,
                    "bytes_toclient": 90,
                },
            },
        }
    )
    assert features["Destination Port"] == 53
    assert features["Flow Duration"] == 1_000_000
    assert features["Average Packet Size"] == 75
