# Standard ADK agent entrypoint file.
# The ADK CLI deploy tool expects to find an 'agent' variable in this file.
from router_agent.router_agent import router_agent as agent
root_agent = agent
