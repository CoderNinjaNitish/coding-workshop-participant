import json
import os
import sys
import unittest


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)

import function


class ProjectApiHandlerTests(unittest.TestCase):
    def test_create_project_endpoint_returns_201(self):
        event = {
            "httpMethod": "POST",
            "path": "/projects",
            "body": json.dumps(
                {
                    "name": "Alpha",
                    "description": "First project",
                    "status": "active",
                    "start_date": "2026-01-01",
                    "end_date": "2026-12-31",
                    "budget": 1500.75,
                }
            ),
        }

        response = function.handler(event, None)

        self.assertEqual(response["statusCode"], 201)
        payload = json.loads(response["body"])
        self.assertIn("project", payload)
        self.assertEqual(payload["project"]["name"], "Alpha")

    def test_list_update_and_delete_project_workflow(self):
        create_response = function.handler(
            {
                "httpMethod": "POST",
                "path": "/projects",
                "body": json.dumps(
                    {
                        "name": "Beta",
                        "description": "Second project",
                        "status": "on_hold",
                        "start_date": "2026-02-01",
                        "end_date": "2026-06-30",
                        "budget": 2500.5,
                    }
                ),
            },
            None,
        )
        created_project = json.loads(create_response["body"])["project"]
        project_id = created_project["id"]

        list_response = function.handler({"httpMethod": "GET", "path": "/projects"}, None)
        self.assertEqual(list_response["statusCode"], 200)
        listed_projects = json.loads(list_response["body"])["projects"]
        self.assertTrue(any(item["id"] == project_id for item in listed_projects))

        update_response = function.handler(
            {
                "httpMethod": "PUT",
                "path": f"/projects/{project_id}",
                "body": json.dumps({"status": "completed", "budget": 3000.0}),
            },
            None,
        )
        self.assertEqual(update_response["statusCode"], 200)
        updated_project = json.loads(update_response["body"])["project"]
        self.assertEqual(updated_project["status"], "completed")

        delete_response = function.handler({"httpMethod": "DELETE", "path": f"/projects/{project_id}"}, None)
        self.assertEqual(delete_response["statusCode"], 200)

    def test_get_project_endpoint_returns_404_when_missing(self):
        response = function.handler({"httpMethod": "GET", "path": "/projects/999999"}, None)

        self.assertEqual(response["statusCode"], 404)
        payload = json.loads(response["body"])
        self.assertIn("error", payload)


if __name__ == "__main__":
    unittest.main()
