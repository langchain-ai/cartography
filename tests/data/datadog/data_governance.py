DESTINATIONS = "/api/v2/logs/config/custom-destinations"
ARCHIVES = "/api/v2/logs/config/archives"
ARCHIVE_ORDER = "/api/v2/logs/config/archive-order"
INDEXES = "/api/v1/logs/config/indexes"
INDEX_ORDER = "/api/v1/logs/config/index-order"
SCANNER = "/api/v2/sensitive-data-scanner/config"
SECRET = "phase-two-secret-sentinel"
GROUP = {"type": "sensitive_data_scanner_group", "id": "shared"}
RULE = {"type": "sensitive_data_scanner_rule", "id": "rule-1"}


def config_responses(enabled=True):
    return {
        DESTINATIONS: {
            "data": [
                {
                    "type": "custom_destination",
                    "id": "shared",
                    "attributes": {
                        "enabled": enabled,
                        "name": SECRET,
                        "query": SECRET,
                        "forwarder_destination": {
                            "type": "http",
                            "endpoint": f"https://example.test/?token={SECRET}",
                            "auth": {"password": SECRET},
                        },
                    },
                }
            ]
        },
        ARCHIVES: {
            "data": [
                {
                    "type": "archives",
                    "id": "shared",
                    "attributes": {
                        "query": SECRET,
                        "name": SECRET,
                        "destination": {"type": "s3", "bucket": SECRET, "path": SECRET},
                    },
                }
            ]
        },
        ARCHIVE_ORDER: {
            "data": {"type": "archive_order", "attributes": {"archive_ids": ["shared"]}}
        },
        INDEXES: {
            "indexes": [
                {
                    "name": SECRET,
                    "num_retention_days": 7,
                    "num_flex_logs_retention_days": 30,
                    "filter": {"query": SECRET},
                    "exclusion_filters": [{"sample_attribute": SECRET}],
                }
            ]
        },
        INDEX_ORDER: {"index_names": [SECRET]},
        SCANNER: {
            "data": {
                "type": "sensitive_data_scanner_configuration",
                "relationships": {"groups": {"data": [GROUP]}},
            },
            "included": [
                dict(
                    GROUP,
                    attributes={
                        "filter": {"query": SECRET},
                        "product_list": ["logs", "apm"],
                        "is_enabled": enabled,
                    },
                    relationships={"rules": {"data": [RULE]}},
                ),
                dict(
                    RULE,
                    attributes={
                        "is_enabled": True,
                        "pattern": SECRET,
                        "namespaces": [SECRET],
                        "suppressions": {"exact_match": [SECRET]},
                        "text_replacement": {
                            "type": "replacement_string",
                            "replacement_string": SECRET,
                        },
                    },
                    relationships={"group": {"data": GROUP}},
                ),
            ],
            "meta": {
                "version": 1,
                "count_limit": 100,
                "group_count_limit": 10,
                "has_highlight_enabled": True,
                "has_multi_pass_enabled": False,
                "is_pci_compliant": False,
            },
            "links": {"self": SCANNER},
        },
    }
