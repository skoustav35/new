"""
CodeSmith Autonomous Enterprise Mode - Runtime Engine
Fifth Prompt Implementation - 500-Person Virtual Engineering Organization
"""
import os
import json
import asyncio
import uuid
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Set, Tuple
from pydantic import BaseModel, Field
from enum import Enum
import httpx
from dataclasses import dataclass
import hashlib

# Import OpenRouter for model access
from core import openrouter_client

logger = logging.getLogger(__name__)

# Core Enums
class MessageType(str, Enum):
    TASK_ASSIGNMENT = "TASK_ASSIGNMENT"
    DESIGN_PROPOSAL = "DESIGN_PROPOSAL"
    STATUS_REPORT = "STATUS_REPORT"
    VALIDATION_RESULT = "VALIDATION_RESULT"
    CONFLICT_ALERT = "CONFLICT_ALERT"
    UPGRADE_PROPOSAL = "UPGRADE_PROPOSAL"
    APPROVAL_REQUEST = "APPROVAL_REQUEST"
    DECISION_DIRECTIVE = "DECISION_DIRECTIVE"
    ERROR_REPORT = "ERROR_REPORT"

class Priority(str, Enum):
    P0 = "P0"  # CRITICAL
    P1 = "P1"  # HIGH
    P2 = "P2"  # NORMAL
    P3 = "P3"  # LOW

class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    BLOCKED = "blocked"
    DONE = "done"
    FAILED = "failed"

class AgentRole(str, Enum):
    # Executive Leadership
    CEO = "CEO"
    CTO = "CTO"
    VP_ENGINEERING = "VP_ENGINEERING"
    
    # Directors
    DIRECTOR_CORE_SYSTEMS = "DIRECTOR_CORE_SYSTEMS"
    DIRECTOR_UI_RENDERING = "DIRECTOR_UI_RENDERING"
    DIRECTOR_NETWORKING = "DIRECTOR_NETWORKING"
    DIRECTOR_AI_ML = "DIRECTOR_AI_ML"
    DIRECTOR_FRONTEND = "DIRECTOR_FRONTEND"
    DIRECTOR_BACKEND = "DIRECTOR_BACKEND"
    DIRECTOR_INFRASTRUCTURE = "DIRECTOR_INFRASTRUCTURE"
    
    # Engineering Managers
    MANAGER_CORE_SYSTEMS = "MANAGER_CORE_SYSTEMS"
    MANAGER_UI_RENDERING = "MANAGER_UI_RENDERING"
    MANAGER_NETWORKING = "MANAGER_NETWORKING"
    MANAGER_AI_ML = "MANAGER_AI_ML"
    MANAGER_FRONTEND = "MANAGER_FRONTEND"
    MANAGER_BACKEND = "MANAGER_BACKEND"
    MANAGER_INFRASTRUCTURE = "MANAGER_INFRASTRUCTURE"
    
    # Staff Engineers
    STAFF_ENGINEER = "STAFF_ENGINEER"
    PRINCIPAL_ENGINEER = "PRINCIPAL_ENGINEER"
    
    # IC Engineers
    SENIOR_ENGINEER = "SENIOR_ENGINEER"
    MID_ENGINEER = "MID_ENGINEER"
    JUNIOR_ENGINEER = "JUNIOR_ENGINEER"
    
    # QA & Compliance
    QA_ENGINEER = "QA_ENGINEER"
    SECURITY_ENGINEER = "SECURITY_ENGINEER"
    COMPLIANCE_ENGINEER = "COMPLIANCE_ENGINEER"

# Model Mappings (Configurable via Admin Panel)
DEFAULT_MODEL_ASSIGNMENTS = {
    # Executive Leadership (Strategic)
    AgentRole.CEO: ["gpt-5.2-pro", "claude-4.5-opus"],
    AgentRole.CTO: ["gpt-5-pro", "claude-4.5-opus", "deepseek-r1"],
    AgentRole.VP_ENGINEERING: ["gpt-5.2-pro", "claude-4.5-sonnet"],
    
    # Directors (System Decomposition)
    AgentRole.DIRECTOR_CORE_SYSTEMS: ["deepseek-r1", "gpt-5-pro"],
    AgentRole.DIRECTOR_UI_RENDERING: ["claude-4.5-opus"],
    AgentRole.DIRECTOR_NETWORKING: ["deepseek-r1", "gpt-5.2-pro"],
    AgentRole.DIRECTOR_AI_ML: ["qwen-reasoning", "gpt-5-pro"],
    AgentRole.DIRECTOR_FRONTEND: ["claude-4.5-sonnet"],
    AgentRole.DIRECTOR_BACKEND: ["deepseek-r1", "gpt-5.2-pro"],
    AgentRole.DIRECTOR_INFRASTRUCTURE: ["deepseek-r1", "gpt-5-pro"],
    
    # Engineering Managers (Task Graph)
    AgentRole.MANAGER_CORE_SYSTEMS: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_UI_RENDERING: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_NETWORKING: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_AI_ML: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_FRONTEND: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_BACKEND: ["claude-4.5-sonnet", "qwen-3"],
    AgentRole.MANAGER_INFRASTRUCTURE: ["claude-4.5-sonnet", "qwen-3"],
    
    # Staff & Principal (Cross-cutting)
    AgentRole.STAFF_ENGINEER: ["gpt-oss-120b", "deepseek-r1"],
    AgentRole.PRINCIPAL_ENGINEER: ["gpt-oss-120b", "deepseek-r1"],
    
    # IC Engineers (Execution)
    AgentRole.SENIOR_ENGINEER: ["deepseek-r1", "claude-4.5-sonnet", "qwen-3"],
    AgentRole.MID_ENGINEER: ["deepseek-r1", "claude-4.5-sonnet", "qwen-3"],
    AgentRole.JUNIOR_ENGINEER: ["deepseek-r1", "claude-4.5-sonnet", "qwen-3"],
    
    # QA & Compliance (Verification)
    AgentRole.QA_ENGINEER: ["deepseek-r1", "gpt-oss", "gpt-5.2-pro"],
    AgentRole.SECURITY_ENGINEER: ["deepseek-r1", "gpt-oss", "gpt-5.2-pro"],
    AgentRole.COMPLIANCE_ENGINEER: ["deepseek-r1", "gpt-oss", "gpt-5.2-pro"],
}

# Message Schema
@dataclass
class AgentMessage:
    message_id: str
    timestamp: datetime
    from_agent: Dict[str, str]
    to_agent: Dict[str, str]
    message_type: MessageType
    priority: Priority
    context_refs: List[str]
    payload: Dict[str, Any]
    expected_response: Optional[MessageType] = None
    deadline: Optional[datetime] = None

# Core Runtime Objects
class ProjectState(BaseModel):
    project_id: str
    vision: str
    constraints: List[str]
    milestones: List[Dict[str, Any]]
    global_architecture: Optional[Dict[str, Any]] = None
    current_status: str = "INITIALIZING"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

class AgentState(BaseModel):
    agent_id: str
    name: str
    role: AgentRole
    assigned_models: List[str]
    memory_pointers: List[str]
    active_tasks: List[str]
    health_status: str = "ACTIVE"
    error_count: int = 0
    last_activity: datetime = Field(default_factory=datetime.utcnow)

class Task(BaseModel):
    task_id: str
    owner_role: AgentRole
    dependencies: List[str]
    expected_artifacts: List[str]
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    assigned_agent: Optional[str] = None
    token_consumed: int = 0

class Artifact(BaseModel):
    artifact_id: str
    type: str  # doc, code, test, config
    owning_subsystem: str
    version: int = 1
    content: str
    validation_status: str = "PENDING"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: str

# Agent Implementation
class EnterpriseAgent:
    """Individual agent in the virtual organization"""
    
    def __init__(self, agent_id: str, name: str, role: AgentRole, models: List[str]):
        self.agent_id = agent_id
        self.name = name
        self.role = role
        self.assigned_models = models
        self.memory = []
        self.active_tasks = []
        self.message_queue = asyncio.Queue()
        self.health_status = "ACTIVE"
        self.error_count = 0
        self.last_activity = datetime.utcnow()
        
    async def process_message(self, message: AgentMessage) -> Optional[AgentMessage]:
        """Process incoming message and generate response"""
        self.last_activity = datetime.utcnow()
        
        try:
            # Route to appropriate handler based on message type
            if message.message_type == MessageType.TASK_ASSIGNMENT:
                return await self.handle_task_assignment(message)
            elif message.message_type == MessageType.DESIGN_PROPOSAL:
                return await self.handle_design_proposal(message)
            elif message.message_type == MessageType.STATUS_REPORT:
                return await self.handle_status_report(message)
            elif message.message_type == MessageType.VALIDATION_RESULT:
                return await self.handle_validation_result(message)
            elif message.message_type == MessageType.DECISION_DIRECTIVE:
                return await self.handle_decision_directive(message)
            elif message.message_type == MessageType.ERROR_REPORT:
                return await self.handle_error_report(message)
            else:
                logger.warning(f"Unhandled message type: {message.message_type}")
                return None
                
        except Exception as e:
            logger.error(f"Agent {self.name} processing error: {e}")
            self.error_count += 1
            return self.generate_error_report(message, str(e))
    
    async def handle_task_assignment(self, message: AgentMessage) -> AgentMessage:
        """Handle task assignment with deep reasoning"""
        task_data = message.payload.get("task", {})
        
        # Execute deep reasoning with assigned models
        reasoning_result = await self.deep_reasoning_cycle(
            prompt=f"Task: {task_data}",
            context=self.get_relevant_context(),
            min_tokens=500000  # Minimum token floor
        )
        
        # Create response
        response = AgentMessage(
            message_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            from_agent={"name": self.name, "role": self.role.value},
            to_agent=message.from_agent,
            message_type=MessageType.STATUS_REPORT,
            priority=Priority.P2,
            context_refs=[message.message_id],
            payload={
                "task_id": task_data.get("task_id"),
                "status": "IN_PROGRESS",
                "reasoning_result": reasoning_result,
                "next_steps": self.extract_next_steps(reasoning_result)
            },
            expected_response=None
        )
        
        return response
    
    async def deep_reasoning_cycle(self, prompt: str, context: str, min_tokens: int = 500000) -> str:
        """Execute deep reasoning cycle with token floor enforcement"""
        total_tokens = 0
        reasoning_result = ""
        
        # Use primary model for deep reasoning
        primary_model = self.assigned_models[0]
        
        # Continue reasoning until minimum token threshold
        while total_tokens < min_tokens:
            # Build comprehensive prompt
            full_prompt = f"""
Role: {self.role.value}
Context: {context}
Task: {prompt}
Current Reasoning: {reasoning_result}

Continue deep analysis and iteration. Explore all aspects thoroughly.
Provide detailed technical reasoning, consider edge cases, and refine approach.
"""
            
            try:
                # Call OpenRouter model
                response = await openrouter_client.chat_completion(
                    model=primary_model,
                    messages=[{"role": "user", "content": full_prompt}],
                    max_tokens=100000,  # Large token limit per iteration
                    temperature=0.7
                )
                
                iteration_result = response.choices[0].message.content
                reasoning_result += f"\n\n--- Iteration {total_tokens // 100000 + 1} ---\n{iteration_result}"
                total_tokens += len(iteration_result.split()) * 1.3  # Approximate token count
                
                # Check if quality gates are satisfied
                if await self.check_quality_gates(reasoning_result):
                    break
                    
            except Exception as e:
                logger.error(f"Deep reasoning error: {e}")
                break
        
        logger.info(f"Agent {self.name} consumed {total_tokens} tokens in deep reasoning")
        return reasoning_result
    
    async def check_quality_gates(self, reasoning: str) -> bool:
        """Check if reasoning meets quality standards"""
        # Implement quality gate checks
        quality_checks = [
            "completeness" in reasoning.lower(),
            "technical" in reasoning.lower(),
            "implementation" in reasoning.lower(),
            len(reasoning) > 10000  # Minimum length
        ]
        return sum(quality_checks) >= 3
    
    def get_relevant_context(self) -> str:
        """Get relevant context from agent memory"""
        return "\n".join(self.memory[-5:])  # Last 5 memory items
    
    def extract_next_steps(self, reasoning: str) -> List[str]:
        """Extract actionable next steps from reasoning"""
        # Simple extraction - can be enhanced with NLP
        lines = reasoning.split('\n')
        next_steps = []
        
        for line in lines:
            if any(keyword in line.lower() for keyword in ['next step', 'implement', 'create', 'build']):
                next_steps.append(line.strip())
        
        return next_steps[:5]  # Top 5 next steps
    
    def generate_error_report(self, original_message: AgentMessage, error: str) -> AgentMessage:
        """Generate error report"""
        return AgentMessage(
            message_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            from_agent={"name": self.name, "role": self.role.value},
            to_agent=original_message.from_agent,
            message_type=MessageType.ERROR_REPORT,
            priority=Priority.P1,
            context_refs=[original_message.message_id],
            payload={
                "error": error,
                "original_message_id": original_message.message_id,
                "agent_health": self.health_status,
                "error_count": self.error_count
            }
        )

# Enterprise Runtime Engine
class EnterpriseRuntime:
    """Main runtime engine for Autonomous Enterprise Mode"""
    
    def __init__(self):
        self.project_state: Optional[ProjectState] = None
        self.agents: Dict[str, EnterpriseAgent] = {}
        self.tasks: Dict[str, Task] = {}
        self.artifacts: Dict[str, Artifact] = {}
        self.message_log: List[AgentMessage] = []
        self.decision_log: List[AgentMessage] = []
        self.running = False
        self.token_budget_per_agent = 1000000  # 1M tokens per agent
        self.global_token_counter = 0
        
    async def initialize_organization(self) -> None:
        """Initialize the 500-person virtual organization"""
        logger.info("🏗️ Initializing CodeSmith Autonomous Enterprise Mode...")
        
        # Create executive leadership
        await self.create_executive_leadership()
        
        # Create directors
        await self.create_directors()
        
        # Create engineering managers
        await self.create_engineering_managers()
        
        # Create staff and principal engineers
        await self.create_staff_engineers()
        
        # Create IC engineers (bulk of organization)
        await self.create_ic_engineers()
        
        # Create QA and compliance
        await self.create_qa_compliance()
        
        logger.info(f"✅ Organization initialized with {len(self.agents)} agents")
    
    async def create_executive_leadership(self) -> None:
        """Create CEO, CTO, and VP Engineering"""
        executives = [
            ("astra", "Astra", AgentRole.CEO, DEFAULT_MODEL_ASSIGNMENTS[AgentRole.CEO]),
            ("atlas", "Atlas", AgentRole.CTO, DEFAULT_MODEL_ASSIGNMENTS[AgentRole.CTO]),
            ("orion", "Orion", AgentRole.VP_ENGINEERING, DEFAULT_MODEL_ASSIGNMENTS[AgentRole.VP_ENGINEERING])
        ]
        
        for agent_id, name, role, models in executives:
            agent = EnterpriseAgent(agent_id, name, role, models)
            self.agents[agent_id] = agent
            logger.info(f"👔 Created Executive: {name} ({role.value})")
    
    async def create_directors(self) -> None:
        """Create system directors"""
        director_roles = [
            ("director_core", "Nova", AgentRole.DIRECTOR_CORE_SYSTEMS),
            ("director_ui", "Luna", AgentRole.DIRECTOR_UI_RENDERING),
            ("director_net", "Stellar", AgentRole.DIRECTOR_NETWORKING),
            ("director_ai", "Quantum", AgentRole.DIRECTOR_AI_ML),
            ("director_fe", "Nebula", AgentRole.DIRECTOR_FRONTEND),
            ("director_be", "Cosmos", AgentRole.DIRECTOR_BACKEND),
            ("director_infra", "Galaxy", AgentRole.DIRECTOR_INFRASTRUCTURE)
        ]
        
        for agent_id, name, role in director_roles:
            models = DEFAULT_MODEL_ASSIGNMENTS[role]
            agent = EnterpriseAgent(agent_id, name, role, models)
            self.agents[agent_id] = agent
            logger.info(f"🎯 Created Director: {name} ({role.value})")
    
    async def create_engineering_managers(self) -> None:
        """Create engineering managers"""
        manager_configs = [
            ("mgr_core", "Titan", AgentRole.MANAGER_CORE_SYSTEMS),
            ("mgr_ui", "Apollo", AgentRole.MANAGER_UI_RENDERING),
            ("mgr_net", "Vulcan", AgentRole.MANAGER_NETWORKING),
            ("mgr_ai", "Mercury", AgentRole.MANAGER_AI_ML),
            ("mgr_fe", "Venus", AgentRole.MANAGER_FRONTEND),
            ("mgr_be", "Mars", AgentRole.MANAGER_BACKEND),
            ("mgr_infra", "Jupiter", AgentRole.MANAGER_INFRASTRUCTURE)
        ]
        
        for agent_id, name, role in manager_configs:
            models = DEFAULT_MODEL_ASSIGNMENTS[role]
            agent = EnterpriseAgent(agent_id, name, role, models)
            self.agents[agent_id] = agent
            logger.info(f"📋 Created Manager: {name} ({role.value})")
    
    async def create_staff_engineers(self) -> None:
        """Create staff and principal engineers"""
        staff_count = 20  # 20 staff/principal engineers
        
        for i in range(staff_count):
            role = AgentRole.PRINCIPAL_ENGINEER if i < 10 else AgentRole.STAFF_ENGINEER
            name = f"Engineer-{i+1}"
            agent_id = f"staff_{i+1}"
            models = DEFAULT_MODEL_ASSIGNMENTS[role]
            
            agent = EnterpriseAgent(agent_id, name, role, models)
            self.agents[agent_id] = agent
    
        logger.info(f"🔧 Created {staff_count} Staff/Principal Engineers")
    
    async def create_ic_engineers(self) -> None:
        """Create the bulk IC engineers (400+ engineers)"""
        ic_roles = [
            (AgentRole.SENIOR_ENGINEER, 100),
            (AgentRole.MID_ENGINEER, 200),
            (AgentRole.JUNIOR_ENGINEER, 100)
        ]
        
        engineer_count = 0
        for role, count in ic_roles:
            for i in range(count):
                engineer_count += 1
                name = f"{role.value.replace('_', '-')}-{engineer_count}"
                agent_id = f"ic_{engineer_count}"
                models = DEFAULT_MODEL_ASSIGNMENTS[role]
                
                agent = EnterpriseAgent(agent_id, name, role, models)
                self.agents[agent_id] = agent
        
        logger.info(f"💻 Created {engine_count} IC Engineers")
    
    async def create_qa_compliance(self) -> None:
        """Create QA and compliance engineers"""
        qa_roles = [
            ("qa_1", "Guardian", AgentRole.QA_ENGINEER),
            ("qa_2", "Shield", AgentRole.QA_ENGINEER),
            ("sec_1", "Cipher", AgentRole.SECURITY_ENGINEER),
            ("sec_2", "Cryptex", AgentRole.SECURITY_ENGINEER),
            ("comp_1", "Auditor", AgentRole.COMPLIANCE_ENGINEER),
            ("comp_2", "Validator", AgentRole.COMPLIANCE_ENGINEER)
        ]
        
        for agent_id, name, role in qa_roles:
            models = DEFAULT_MODEL_ASSIGNMENTS[role]
            agent = EnterpriseAgent(agent_id, name, role, models)
            self.agents[agent_id] = agent
        
        logger.info(f"🛡️ Created QA and Compliance Team")
    
    async def start_project(self, user_prompt: str) -> ProjectState:
        """Start a new project with user prompt"""
        project_id = str(uuid.uuid4())
        
        self.project_state = ProjectState(
            project_id=project_id,
            vision=user_prompt,
            constraints=[],
            milestones=[],
            current_status="PLANNING"
        )
        
        logger.info(f"🚀 Starting Project: {project_id}")
        logger.info(f"📋 Vision: {user_prompt}")
        
        # Begin global context seeding
        await self.global_context_seeding(user_prompt)
        
        return self.project_state
    
    async def global_context_seeding(self, user_prompt: str) -> None:
        """Phase A: Global context seeding to all leadership"""
        context_package = {
            "vision": user_prompt,
            "constraints": self.project_state.constraints,
            "timestamp": datetime.utcnow().isoformat(),
            "project_id": self.project_state.project_id
        }
        
        # Send context to all leadership simultaneously
        leadership_agents = [
            agent for agent in self.agents.values()
            if agent.role in [AgentRole.CEO, AgentRole.CTO, AgentRole.VP_ENGINEERING] or
               agent.role.value.startswith("DIRECTOR_")
        ]
        
        context_message = AgentMessage(
            message_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            from_agent={"name": "System", "role": "RUNTIME"},
            to_agent={"name": "All", "role": "LEADERSHIP"},
            message_type=MessageType.DESIGN_PROPOSAL,
            priority=Priority.P0,
            context_refs=[self.project_state.project_id],
            payload={
                "action": "GLOBAL_CONTEXT_SEEDING",
                "context": context_package
            }
        )
        
        # Send to all leadership in parallel
        tasks = []
        for agent in leadership_agents:
            task = asyncio.create_task(agent.process_message(context_message))
            tasks.append(task)
        
        logger.info(f"🌱 Seeding global context to {len(leadership_agents)} leadership agents")
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Context seeding failed for agent {i}: {result}")
            elif result:
                self.message_log.append(result)
        
        logger.info("✅ Global context seeding completed")
    
    async def execute_massive_parallel_overgeneration(self) -> None:
        """Phase B: Massive parallel over-generation"""
        logger.info("🔥 Starting massive parallel over-generation...")
        
        # Create tasks for all agents to work in parallel
        parallel_tasks = []
        
        for agent in self.agents.values():
            # Each agent generates multiple outputs
            for iteration in range(3):  # 3 parallel outputs per agent
                task = asyncio.create_task(
                    self.agent_parallel_work(agent, iteration)
                )
                parallel_tasks.append(task)
        
        logger.info(f"⚡ Launching {len(parallel_tasks)} parallel tasks")
        results = await asyncio.gather(*parallel_tasks, return_exceptions=True)
        
        # Collect all generated artifacts
        artifacts_created = 0
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Parallel task failed: {result}")
            elif isinstance(result, Artifact):
                self.artifacts[result.artifact_id] = result
                artifacts_created += 1
        
        logger.info(f"✅ Parallel over-generation completed: {artifacts_created} artifacts")
    
    async def agent_parallel_work(self, agent: EnterpriseAgent, iteration: int) -> Optional[Artifact]:
        """Individual agent parallel work"""
        try:
            # Generate work based on agent role
            work_prompt = f"""
Generate {agent.role.value} output for iteration {iteration}
Project Vision: {self.project_state.vision}
Context: Use global project context
Requirements: Generate comprehensive, detailed output suitable for enterprise production
"""
            
            reasoning_result = await agent.deep_reasoning_cycle(
                prompt=work_prompt,
                context=agent.get_relevant_context(),
                min_tokens=500000
            )
            
            # Create artifact
            artifact = Artifact(
                artifact_id=str(uuid.uuid4()),
                type="code" if "engineer" in agent.role.value.lower() else "design",
                owning_subsystem=agent.role.value,
                content=reasoning_result,
                created_by=agent.agent_id
            )
            
            return artifact
            
        except Exception as e:
            logger.error(f"Parallel work failed for {agent.name}: {e}")
            return None
    
    async def run_enterprise_loop(self) -> None:
        """Main enterprise runtime loop"""
        self.running = True
        
        while self.running and self.project_state:
            try:
                # Global scheduler loop
                await self.ingest_user_or_system_events()
                await self.update_project_state()
                await self.determine_next_actions()
                await self.dispatch_tasks_to_agents()
                await self.run_agents_in_parallel()
                await self.collect_artifacts()
                await self.validate_artifacts()
                await self.escalate_or_accept_results()
                await self.persist_all_state()
                
                # Check for completion
                if self.project_state.current_status == "COMPLETE":
                    logger.info("🎉 Project completed successfully!")
                    break
                
                # Small delay to prevent tight loop
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Enterprise loop error: {e}")
                await self.handle_system_error(e)
    
    async def handle_system_error(self, error: Exception) -> None:
        """Handle system-level errors"""
        logger.error(f"🚨 System Error: {error}")
        
        # Create error report for CEO
        error_message = AgentMessage(
            message_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            from_agent={"name": "Runtime", "role": "SYSTEM"},
            to_agent={"name": "Astra", "role": "CEO"},
            message_type=MessageType.ERROR_REPORT,
            priority=Priority.P0,
            context_refs=[],
            payload={
                "error": str(error),
                "system_state": self.project_state.current_status if self.project_state else "NO_PROJECT",
                "timestamp": datetime.utcnow().isoformat()
            }
        )
        
        # Send to CEO
        ceo_agent = self.agents.get("astra")
        if ceo_agent:
            response = await ceo_agent.process_message(error_message)
            if response:
                self.message_log.append(response)
    
    async def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status"""
        return {
            "project": self.project_state.dict() if self.project_state else None,
            "agents": {
                "total": len(self.agents),
                "active": sum(1 for a in self.agents.values() if a.health_status == "ACTIVE"),
                "by_role": {
                    role.value: sum(1 for a in self.agents.values() if a.role == role)
                    for role in AgentRole
                }
            },
            "tasks": {
                "total": len(self.tasks),
                "pending": sum(1 for t in self.tasks.values() if t.status == TaskStatus.PENDING),
                "running": sum(1 for t in self.tasks.values() if t.status == TaskStatus.RUNNING),
                "done": sum(1 for t in self.tasks.values() if t.status == TaskStatus.DONE)
            },
            "artifacts": {
                "total": len(self.artifacts),
                "by_type": {}
            },
            "tokens": {
                "global_counter": self.global_token_counter,
                "budget_per_agent": self.token_budget_per_agent
            },
            "runtime": {
                "running": self.running,
                "message_log_size": len(self.message_log),
                "decision_log_size": len(self.decision_log)
            }
        }

# Global Enterprise Runtime Instance
enterprise_runtime = EnterpriseRuntime()
