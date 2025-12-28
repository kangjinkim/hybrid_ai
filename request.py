"""
This module defines the Request class, a data container for reschedule requests.
"""

class Request:
    """
    A simple data structure to hold parsed request information.
    """
    def __init__(self, rtype):
        """
        Initializes the Request object.

        Args:
            rtype (str): The type of the request, e.g., 'time_req' or 'resource_req'.
        """
        self.rtype = rtype
        self.task = None
        self.desired_time = None
        self.required_resource = None
        self.resource_amount = None

    def __repr__(self):
        if self.rtype == "time_req":
            return (f"Request(type={self.rtype}, task={self.task}, "
                    f"time={self.desired_time})")
        elif self.rtype == "resource_req":
            return (f"Request(type={self.rtype}, task={self.task}, "
                    f"time={self.desired_time}, res={self.required_resource}, "
                    f"amount={self.resource_amount})")
        return "Request(empty)"

    def load_from_req_list(self, req_list):
        """
        Parses a request list and populates the object's attributes.

        Args:
            req_list (list): The request data, e.g., [task, time] or
                             [task, time, resource, amount].
        """
        if self.rtype == "time_req" and len(req_list) >= 2:
            self.task = req_list[0]
            self.desired_time = req_list[1]
        elif self.rtype == "resource_req" and len(req_list) >= 4:
            self.task = req_list[0]
            self.desired_time = req_list[1]
            self.required_resource = req_list[2]
            self.resource_amount = req_list[3]
        else:
            print(f"Warning: Mismatch between rtype '{self.rtype}' and "
                  f"req_list length {len(req_list)}. Could not parse.")