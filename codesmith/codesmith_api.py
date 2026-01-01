"""
CodeSmith Autonomous Enterprise Mode - API Layer
Fifth Prompt Implementation - REST API for Enterprise Runtime
"""
import os
import json
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse

from .enterprise_runtime import (
    enterprise_runtime,
    ProjectState,
    AgentMessage,
    MessageType,
    Priority
)

logger = logging.getLogger(__name__)

# Request/Response Models
class EnterpriseProjectRequest(BaseModel):
    user_prompt: str = Field(..., description="User's system description")
    constraints: List[str] = Field(default=[], description="System constraints")
    budget_per_agent: int = Field(default=1000000, description="Token budget per agent")
    auto_approve_upgrades: bool = Field(default=False, description="Auto-approve system upgrades")

class EnterpriseProjectResponse(BaseModel):
    project_id: str
    status: str
    message: str
    organization_size: int
    estimated_tokens: int

class AgentConfigurationRequest(BaseModel):
    agent_role: str
    new_models: List[str]
    token_budget: Optional[int] = None

class SystemControlRequest(BaseModel):
    action: str  # pause, resume, stop
    target: Optional[str] = None  # specific agent or department
    reason: Optional[str] = None

class UpgradeApprovalRequest(BaseModel):
    upgrade_id: str
    approved: bool
    modifications: Optional[Dict[str, Any]] = None

# API Implementation
class CodeSmithAPI:
    """CodeSmith Enterprise Mode API"""
    
    def __init__(self):
        self.runtime = enterprise_runtime
        self.active_projects: Dict[str, ProjectState] = {}
        self.project_streams: Dict[str, List[str]] = {}
    
    async def initialize_enterprise_mode(self) -> Dict[str, Any]:
        """Initialize the enterprise organization"""
        try:
            await self.runtime.initialize_organization()
            
            return {
                "status": "SUCCESS",
                "message": "CodeSmith Autonomous Enterprise Mode initialized",
                "organization_size": len(self.runtime.agents),
                "executive_leadership": len([a for a in self.runtime.agents.values() if a.role.value in ["CEO", "CTO", "VP_ENGINEERING"]]),
                "directors": len([a for a in self.runtime.agents.values() if a.role.value.startswith("DIRECTOR_")]),
                "managers": len([a for a in self.runtime.agents.values() if a.role.value.startswith("MANAGER_")]),
                "engineers": len([a for a in self.runtime.agents.values() if "ENGINEER" in a.role.value]),
                "qa_compliance": len([a for a in self.runtime.agents.values() if any(role in a.role.value for role in ["QA", "SECURITY", "COMPLIANCE"])]),
                "timestamp": datetime.utcnow().isoformat()
            }
        except Exception as e:
            logger.error(f"Enterprise initialization failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to initialize enterprise: {str(e)}"
            )
    
    async def start_enterprise_project(self, request: EnterpriseProjectRequest) -> EnterpriseProjectResponse:
        """Start a new enterprise project"""
        try:
            # Set token budget
            self.runtime.token_budget_per_agent = request.budget_per_agent
            
            # Start project
            project_state = await self.runtime.start_project(request.user_prompt)
            project_state.constraints = request.constraints
            
            # Store active project
            self.active_projects[project_state.project_id] = project_state
            self.project_streams[project_state.project_id] = []
            
            # Start enterprise loop in background
            asyncio.create_task(self.runtime.run_enterprise_loop())
            
            # Calculate estimated tokens
            estimated_tokens = len(self.runtime.agents) * request.budget_per_agent
            
            response = EnterpriseProjectResponse(
                project_id=project_state.project_id,
                status="RUNNING",
                message="Enterprise project started successfully",
                organization_size=len(self.runtime.agents),
                estimated_tokens=estimated_tokens
            )
            
            logger.info(f"🚀 Enterprise project started: {project_state.project_id}")
            return response
            
        except Exception as e:
            logger.error(f"Failed to start enterprise project: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to start project: {str(e)}"
            )
    
    async def get_project_status(self, project_id: str) -> Dict[str, Any]:
        """Get detailed project status"""
        if project_id not in self.active_projects:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        try:
            system_status = await self.runtime.get_system_status()
            project_state = self.active_projects[project_id]
            
            return {
                "project": project_state.dict(),
                "system": system_status,
                "recent_messages": [
                    {
                        "message_id": msg.message_id,
                        "from": msg.from_agent,
                        "to": msg.to_agent,
                        "type": msg.message_type.value,
                        "priority": msg.priority.value,
                        "timestamp": msg.timestamp.isoformat()
                    }
                    for msg in self.runtime.message_log[-20:]  # Last 20 messages
                ],
                "artifacts": [
                    {
                        "artifact_id": artifact.artifact_id,
                        "type": artifact.type,
                        "owning_subsystem": artifact.owning_subsystem,
                        "version": artifact.version,
                        "validation_status": artifact.validation_status,
                        "created_at": artifact.created_at.isoformat(),
                        "created_by": artifact.created_by
                    }
                    for artifact in list(self.runtime.artifacts.values())[-50:]  # Last 50 artifacts
                ]
            }
        except Exception as e:
            logger.error(f"Failed to get project status: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to get status: {str(e)}"
            )
    
    async def stream_project_updates(self, project_id: str):
        """Stream real-time project updates"""
        if project_id not in self.active_projects:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        async def generate_updates():
            last_message_count = 0
            last_artifact_count = 0
            
            while project_id in self.active_projects:
                try:
                    # Check for new messages
                    current_message_count = len(self.runtime.message_log)
                    current_artifact_count = len(self.runtime.artifacts)
                    
                    if current_message_count > last_message_count:
                        new_messages = self.runtime.message_log[last_message_count:]
                        for msg in new_messages:
                            update = {
                                "type": "message",
                                "timestamp": datetime.utcnow().isoformat(),
                                "data": {
                                    "message_id": msg.message_id,
                                    "from": msg.from_agent,
                                    "to": msg.to_agent,
                                    "message_type": msg.message_type.value,
                                    "priority": msg.priority.value,
                                    "payload_summary": str(msg.payload)[:200] + "..." if len(str(msg.payload)) > 200 else str(msg.payload)
                                }
                            }
                            yield f"data: {json.dumps(update)}\n\n"
                        last_message_count = current_message_count
                    
                    if current_artifact_count > last_artifact_count:
                        new_artifacts = list(self.runtime.artifacts.values())[last_artifact_count:]
                        for artifact in new_artifacts:
                            update = {
                                "type": "artifact",
                                "timestamp": datetime.utcnow().isoformat(),
                                "data": {
                                    "artifact_id": artifact.artifact_id,
                                    "type": artifact.type,
                                    "owning_subsystem": artifact.owning_subsystem,
                                    "validation_status": artifact.validation_status,
                                    "content_preview": artifact.content[:200] + "..." if len(artifact.content) > 200 else artifact.content
                                }
                            }
                            yield f"data: {json.dumps(update)}\n\n"
                        last_artifact_count = current_artifact_count
                    
                    # Send periodic status updates
                    system_status = await self.runtime.get_system_status()
                    status_update = {
                        "type": "status",
                        "timestamp": datetime.utcnow().isoformat(),
                        "data": system_status
                    }
                    yield f"data: {json.dumps(status_update)}\n\n"
                    
                    await asyncio.sleep(1)  # Update every second
                    
                except Exception as e:
                    logger.error(f"Stream error: {e}")
                    error_update = {
                        "type": "error",
                        "timestamp": datetime.utcnow().isoformat(),
                        "data": {"error": str(e)}
                    }
                    yield f"data: {json.dumps(error_update)}\n\n"
                    break
        
        return StreamingResponse(
            generate_updates(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*"
            }
        )
    
    async def get_organization_chart(self) -> Dict[str, Any]:
        """Get detailed organization chart"""
        try:
            org_chart = {
                "executive_leadership": [],
                "directors": [],
                "managers": [],
                "staff_engineers": [],
                "ic_engineers": {
                    "senior": [],
                    "mid": [],
                    "junior": []
                },
                "qa_compliance": []
            }
            
            for agent in self.runtime.agents.values():
                agent_info = {
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "role": agent.role.value,
                    "assigned_models": agent.assigned_models,
                    "health_status": agent.health_status,
                    "active_tasks": len(agent.active_tasks),
                    "error_count": agent.error_count,
                    "last_activity": agent.last_activity.isoformat()
                }
                
                if agent.role.value in ["CEO", "CTO", "VP_ENGINEERING"]:
                    org_chart["executive_leadership"].append(agent_info)
                elif agent.role.value.startswith("DIRECTOR_"):
                    org_chart["directors"].append(agent_info)
                elif agent.role.value.startswith("MANAGER_"):
                    org_chart["managers"].append(agent_info)
                elif agent.role.value in ["STAFF_ENGINEER", "PRINCIPAL_ENGINEER"]:
                    org_chart["staff_engineers"].append(agent_info)
                elif agent.role.value == "SENIOR_ENGINEER":
                    org_chart["ic_engineers"]["senior"].append(agent_info)
                elif agent.role.value == "MID_ENGINEER":
                    org_chart["ic_engineers"]["mid"].append(agent_info)
                elif agent.role.value == "JUNIOR_ENGINEER":
                    org_chart["ic_engineers"]["junior"].append(agent_info)
                elif any(role in agent.role.value for role in ["QA", "SECURITY", "COMPLIANCE"]):
                    org_chart["qa_compliance"].append(agent_info)
            
            return {
                "organization": org_chart,
                "total_agents": len(self.runtime.agents),
                "reporting_structure": self.build_reporting_structure(),
                "model_assignments": self.get_model_assignments_summary()
            }
            
        except Exception as e:
            logger.error(f"Failed to get organization chart: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to get organization chart: {str(e)}"
            )
    
    def build_reporting_structure(self) -> Dict[str, Any]:
        """Build hierarchical reporting structure"""
        structure = {
            "Board": {"User"},
            "CEO": {"Astra"},
            "CTO": {"Atlas"},
            "VP_Engineering": {"Orion"},
            "Directors": {},
            "Managers": {},
            "Engineers": {},
            "QA_Compliance": {}
        }
        
        # Group agents by role
        role_groups = {}
        for agent in self.runtime.agents.values():
            role = agent.role.value
            if role not in role_groups:
                role_groups[role] = []
            role_groups[role].append(agent.name)
        
        # Build hierarchy
        structure["Directors"] = {role: names for role, names in role_groups.items() if role.startswith("DIRECTOR_")}
        structure["Managers"] = {role: names for role, names in role_groups.items() if role.startswith("MANAGER_")}
        structure["Engineers"] = {
            "Staff_Principal": role_groups.get("STAFF_ENGINEER", []) + role_groups.get("PRINCIPAL_ENGINEER", []),
            "Senior": role_groups.get("SENIOR_ENGINEER", []),
            "Mid": role_groups.get("MID_ENGINEER", []),
            "Junior": role_groups.get("JUNIOR_ENGINEER", [])
        }
        structure["QA_Compliance"] = {role: names for role, names in role_groups.items() if any(x in role for x in ["QA", "SECURITY", "COMPLIANCE"])}
        
        return structure
    
    def get_model_assignments_summary(self) -> Dict[str, Any]:
        """Get summary of model assignments"""
        model_usage = {}
        
        for agent in self.runtime.agents.values():
            for model in agent.assigned_models:
                if model not in model_usage:
                    model_usage[model] = {"roles": [], "agent_count": 0}
                model_usage[model]["roles"].append(agent.role.value)
                model_usage[model]["agent_count"] += 1
        
        # Remove duplicates
        for model in model_usage:
            model_usage[model]["roles"] = list(set(model_usage[model]["roles"]))
        
        return model_usage
    
    async def configure_agent_models(self, request: AgentConfigurationRequest) -> Dict[str, Any]:
        """Configure models for specific agent role"""
        try:
            from .enterprise_runtime import AgentRole
            
            # Convert string to enum
            try:
                target_role = AgentRole(request.agent_role)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid agent role: {request.agent_role}"
                )
            
            # Update models for all agents with this role
            updated_agents = []
            for agent in self.runtime.agents.values():
                if agent.role == target_role:
                    agent.assigned_models = request.new_models
                    updated_agents.append(agent.agent_id)
            
            # Update token budget if provided
            if request.token_budget:
                self.runtime.token_budget_per_agent = request.token_budget
            
            return {
                "status": "SUCCESS",
                "message": f"Updated models for {len(updated_agents)} agents with role {request.agent_role}",
                "updated_agents": updated_agents,
                "new_models": request.new_models,
                "token_budget": self.runtime.token_budget_per_agent
            }
            
        except Exception as e:
            logger.error(f"Failed to configure agent models: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to configure models: {str(e)}"
            )
    
    async def control_system(self, request: SystemControlRequest) -> Dict[str, Any]:
        """Control system execution"""
        try:
            if request.action == "pause":
                self.runtime.running = False
                message = "System paused"
            elif request.action == "resume":
                self.runtime.running = True
                # Resume enterprise loop
                asyncio.create_task(self.runtime.run_enterprise_loop())
                message = "System resumed"
            elif request.action == "stop":
                self.runtime.running = False
                # Clear active projects
                self.active_projects.clear()
                message = "System stopped"
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid action: {request.action}"
                )
            
            return {
                "status": "SUCCESS",
                "action": request.action,
                "target": request.target,
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"System control failed: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"System control failed: {str(e)}"
            )
    
    async def get_token_usage_report(self) -> Dict[str, Any]:
        """Get detailed token usage report"""
        try:
            total_agents = len(self.runtime.agents)
            budget_per_agent = self.runtime.token_budget_per_agent
            total_budget = total_agents * budget_per_agent
            global_counter = self.runtime.global_token_counter
            
            # Calculate usage by role
            usage_by_role = {}
            for agent in self.runtime.agents.values():
                role = agent.role.value
                if role not in usage_by_role:
                    usage_by_role[role] = {
                        "agent_count": 0,
                        "models": set(),
                        "estimated_usage": 0
                    }
                usage_by_role[role]["agent_count"] += 1
                usage_by_role[role]["models"].update(agent.assigned_models)
            
            # Convert sets to lists
            for role in usage_by_role:
                usage_by_role[role]["models"] = list(usage_by_role[role]["models"])
                usage_by_role[role]["estimated_usage"] = usage_by_role[role]["agent_count"] * budget_per_agent
            
            return {
                "summary": {
                    "total_agents": total_agents,
                    "budget_per_agent": budget_per_agent,
                    "total_budget": total_budget,
                    "global_token_counter": global_counter,
                    "budget_utilization": (global_counter / total_budget * 100) if total_budget > 0 else 0
                },
                "usage_by_role": usage_by_role,
                "model_assignments": self.get_model_assignments_summary(),
                "timestamp": datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to get token usage report: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to get token usage: {str(e)}"
            )
    
    async def get_decision_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get decision log with filtering"""
        try:
            decisions = self.runtime.decision_log[-limit:] if limit > 0 else self.runtime.decision_log
            
            return [
                {
                    "message_id": decision.message_id,
                    "timestamp": decision.timestamp.isoformat(),
                    "from_agent": decision.from_agent,
                    "to_agent": decision.to_agent,
                    "message_type": decision.message_type.value,
                    "priority": decision.priority.value,
                    "payload": decision.payload,
                    "context_refs": decision.context_refs
                }
                for decision in decisions
            ]
            
        except Exception as e:
            logger.error(f"Failed to get decision log: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to get decision log: {str(e)}"
            )

# Global API Instance
codesmith_api = CodeSmithAPI()
