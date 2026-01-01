"""
Enhanced Credit System with balance tracking, deduction logic, purchase records, and transaction history
Supports complex pricing models, subscription benefits, and detailed audit trails
"""
import os
import json
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pydantic import BaseModel, Field
from enum import Enum
from dataclasses import dataclass

class TransactionType(str, Enum):
    CREDIT = "credit"
    DEBIT = "debit"
    PURCHASE = "purchase"
    REFUND = "refund"
    BONUS = "bonus"
    SUBSCRIPTION = "subscription"
    PENALTY = "penalty"

class Tier(str, Enum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"

class RequestComplexity(str, Enum):
    NORMAL = "normal"
    HYPER = "hyper"
    PREMIUM = "premium"
    ENTERPRISE = "enterprise"

class Transaction(BaseModel):
    id: str
    user_id: str
    type: TransactionType
    amount: int
    description: str
    timestamp: datetime
    balance_after: int
    metadata: Optional[Dict[str, Any]] = None
    reference_id: Optional[str] = None  # For related transactions
    tier_at_time: str
    request_type: Optional[str] = None
    complexity: Optional[RequestComplexity] = None

class CreditPackage(BaseModel):
    id: str
    name: str
    credits: int
    bonus_credits: int = 0
    price_usd: float
    stripe_price_id: Optional[str] = None
    razorpay_plan_id: Optional[str] = None
    popular: bool = False
    limited_time: bool = False
    expires_at: Optional[datetime] = None
    tier_requirement: Optional[Tier] = None

class SubscriptionPlan(BaseModel):
    id: str
    name: str
    tier: Tier
    price_usd: float
    billing_cycle: str  # "monthly", "yearly"
    credits_per_month: int
    features: List[str]
    stripe_price_id: Optional[str] = None
    razorpay_plan_id: Optional[str] = None
    is_active: bool = True

class CreditUsage(BaseModel):
    user_id: str
    date: datetime
    request_type: str
    complexity: RequestComplexity
    credits_used: int
    tier: str
    model_used: str
    processing_time: float
    success: bool
    error_message: Optional[str] = None

@dataclass
class CostCalculation:
    base_cost: int
    tier_multiplier: float
    complexity_multiplier: float
    final_cost: int
    reasoning: str

class EnhancedCreditManager:
    def __init__(self):
        self.credit_value_usd = 0.10  # 1 credit = $0.10
        
        # Tier configurations
        self.tier_configs = {
            Tier.FREE: {
                "initial_credits": 10,
                "monthly_credits": 0,
                "cost_multipliers": {
                    "normal": 1.0,
                    "hyper": 2.0,
                    "premium": 5.0,
                    "enterprise": 10.0
                }
            },
            Tier.PRO: {
                "initial_credits": 100,
                "monthly_credits": 500,
                "cost_multipliers": {
                    "normal": 0.0,  # Free for pro
                    "hyper": 0.5,
                    "premium": 1.0,
                    "enterprise": 2.0
                }
            },
            Tier.ENTERPRISE: {
                "initial_credits": 1000,
                "monthly_credits": 5000,
                "cost_multipliers": {
                    "normal": 0.0,  # Free for enterprise
                    "hyper": 0.0,  # Free for enterprise
                    "premium": 0.2,
                    "enterprise": 0.5
                }
            }
        }
        
        # Request type costs (base costs before multipliers)
        self.base_costs = {
            "search": 1,
            "coding": 5,
            "verification": 2,
            "reasoning": 1,
            "planning": 3,
            "testing": 2,
            "deployment": 4,
            "education": 1,
            "trading": 2,
            "creative": 3,
            "image_generation": 4,
            "hyper_search": 2,
            "multi_agent": 8
        }
        
        # Initialize credit packages
        self.credit_packages = [
            CreditPackage(
                id="starter",
                name="Starter Pack",
                credits=50,
                bonus_credits=5,
                price_usd=5.0,
                popular=True
            ),
            CreditPackage(
                id="pro",
                name="Pro Pack", 
                credits=200,
                bonus_credits=25,
                price_usd=18.0
            ),
            CreditPackage(
                id="enterprise",
                name="Enterprise Pack",
                credits=1000,
                bonus_credits=200,
                price_usd=80.0
            ),
            CreditPackage(
                id="mega",
                name="Mega Pack",
                credits=5000,
                bonus_credits=1500,
                price_usd=350.0,
                tier_requirement=Tier.PRO
            )
        ]
        
        # Initialize subscription plans
        self.subscription_plans = [
            SubscriptionPlan(
                id="coding_supreme",
                name="Coding Supreme",
                tier=Tier.PRO,
                price_usd=5.0,
                billing_cycle="monthly",
                credits_per_month=500,
                features=[
                    "Unlimited normal coding requests",
                    "Advanced multi-agent system",
                    "Priority processing",
                    "Code deployment tools",
                    "Project management"
                ]
            ),
            SubscriptionPlan(
                id="edu_supreme",
                name="EDU Supreme",
                tier=Tier.PRO,
                price_usd=5.0,
                billing_cycle="monthly",
                credits_per_month=300,
                features=[
                    "AI tutor access",
                    "Unlimited learning materials",
                    "Quiz generation",
                    "Personalized learning paths",
                    "Progress tracking"
                ]
            ),
            SubscriptionPlan(
                id="trading_supreme",
                name="Trading Supreme",
                tier=Tier.PRO,
                price_usd=5.0,
                billing_cycle="monthly",
                credits_per_month=400,
                features=[
                    "Advanced market analysis",
                    "Real-time data",
                    "Risk assessment tools",
                    "Strategy backtesting",
                    "Portfolio tracking"
                ]
            ),
            SubscriptionPlan(
                id="creative_supreme",
                name="Creative Supreme",
                tier=Tier.PRO,
                price_usd=5.0,
                billing_cycle="monthly",
                credits_per_month=350,
                features=[
                    "Unlimited image generation",
                    "Advanced editing tools",
                    "Style transfer",
                    "High-resolution exports",
                    "Creative workflows"
                ]
            ),
            SubscriptionPlan(
                id="enterprise_all",
                name="Enterprise All-Access",
                tier=Tier.ENTERPRISE,
                price_usd=29.0,
                billing_cycle="monthly",
                credits_per_month=10000,
                features=[
                    "All Supreme features included",
                    "Unlimited requests",
                    "Priority support",
                    "Custom integrations",
                    "Advanced analytics",
                    "White-label options"
                ]
            )
        ]
        
        # In-memory storage (replace with database in production)
        self.user_balances: Dict[str, int] = {}
        self.transactions: Dict[str, Transaction] = {}
        self.user_transactions: Dict[str, List[str]] = {}
        self.user_subscriptions: Dict[str, Dict[str, Any]] = {}
        self.usage_history: Dict[str, List[CreditUsage]] = {}
        self.monthly_allowances: Dict[str, Dict[str, Any]] = {}

    def calculate_cost(self, request_type: str, tier: Tier, complexity: RequestComplexity = RequestComplexity.NORMAL) -> CostCalculation:
        """Calculate credit cost with detailed reasoning"""
        base_cost = self.base_costs.get(request_type, 1)
        
        tier_config = self.tier_configs[tier]
        tier_multiplier = tier_config["cost_multipliers"][complexity.value]
        
        # Apply complexity multiplier
        complexity_multipliers = {
            RequestComplexity.NORMAL: 1.0,
            RequestComplexity.HYPER: 1.5,
            RequestComplexity.PREMIUM: 2.0,
            RequestComplexity.ENTERPRISE: 3.0
        }
        complexity_multiplier = complexity_multipliers[complexity]
        
        # Calculate final cost
        final_cost = int(base_cost * tier_multiplier * complexity_multiplier)
        final_cost = max(0, final_cost)  # Ensure no negative costs
        
        # Generate reasoning
        reasoning_parts = []
        reasoning_parts.append(f"Base cost: {base_cost} credits for {request_type}")
        
        if tier_multiplier == 0:
            reasoning_parts.append(f"Free for {tier.value} tier")
        else:
            reasoning_parts.append(f"Tier multiplier: {tier_multiplier}x for {tier.value}")
        
        if complexity_multiplier != 1.0:
            reasoning_parts.append(f"Complexity multiplier: {complexity_multiplier}x for {complexity.value}")
        
        reasoning = " → ".join(reasoning_parts)
        
        return CostCalculation(
            base_cost=base_cost,
            tier_multiplier=tier_multiplier,
            complexity_multiplier=complexity_multiplier,
            final_cost=final_cost,
            reasoning=reasoning
        )

    def can_afford(self, user_id: str, request_type: str, tier: Tier, complexity: RequestComplexity = RequestComplexity.NORMAL) -> Tuple[bool, CostCalculation]:
        """Check if user can afford the request"""
        cost_calc = self.calculate_cost(request_type, tier, complexity)
        balance = self.get_user_balance(user_id)
        return balance >= cost_calc.final_cost, cost_calc

    def deduct_credits(self, user_id: str, request_type: str, tier: Tier, complexity: RequestComplexity = RequestComplexity.NORMAL, metadata: Optional[Dict[str, Any]] = None) -> Transaction:
        """Deduct credits for a request"""
        can_afford, cost_calc = self.can_afford(user_id, request_type, tier, complexity)
        
        if not can_afford:
            raise ValueError(f"Insufficient credits. Required: {cost_calc.final_cost}, Available: {self.get_user_balance(user_id)}")
        
        if cost_calc.final_cost == 0:
            # No cost for this tier/request type
            return None
        
        description = f"{request_type.title()} request ({complexity.value})"
        if metadata and "model" in metadata:
            description += f" - {metadata['model']}"
        
        transaction_metadata = {
            "cost_calculation": {
                "base_cost": cost_calc.base_cost,
                "tier_multiplier": cost_calc.tier_multiplier,
                "complexity_multiplier": cost_calc.complexity_multiplier,
                "final_cost": cost_calc.final_cost,
                "reasoning": cost_calc.reasoning
            }
        }
        
        if metadata:
            transaction_metadata.update(metadata)
        
        return self.debit_user(
            user_id=user_id,
            amount=cost_calc.final_cost,
            description=description,
            request_type=request_type,
            complexity=complexity,
            metadata=transaction_metadata
        )

    def get_user_balance(self, user_id: str) -> int:
        """Get user's current credit balance"""
        return self.user_balances.get(user_id, self.tier_configs[Tier.FREE]["initial_credits"])

    def credit_user(self, user_id: str, amount: int, description: str, transaction_type: TransactionType = TransactionType.CREDIT, metadata: Optional[Dict[str, Any]] = None, reference_id: Optional[str] = None) -> Transaction:
        """Add credits to user account"""
        current_balance = self.get_user_balance(user_id)
        new_balance = current_balance + amount
        
        transaction = Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=transaction_type,
            amount=amount,
            description=description,
            timestamp=datetime.utcnow(),
            balance_after=new_balance,
            metadata=metadata,
            reference_id=reference_id,
            tier_at_time=self._get_user_tier(user_id)
        )
        
        self._add_transaction(transaction)
        return transaction

    def debit_user(self, user_id: str, amount: int, description: str, request_type: Optional[str] = None, complexity: Optional[RequestComplexity] = None, metadata: Optional[Dict[str, Any]] = None) -> Transaction:
        """Deduct credits from user account"""
        current_balance = self.get_user_balance(user_id)
        
        if current_balance < amount:
            raise ValueError(f"Insufficient credits. Required: {amount}, Available: {current_balance}")
        
        new_balance = current_balance - amount
        
        transaction = Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=TransactionType.DEBIT,
            amount=amount,
            description=description,
            timestamp=datetime.utcnow(),
            balance_after=new_balance,
            metadata=metadata,
            tier_at_time=self._get_user_tier(user_id),
            request_type=request_type,
            complexity=complexity
        )
        
        self._add_transaction(transaction)
        return transaction

    def _add_transaction(self, transaction: Transaction):
        """Add transaction to records"""
        self.transactions[transaction.id] = transaction
        
        if transaction.user_id not in self.user_transactions:
            self.user_transactions[transaction.user_id] = []
        
        self.user_transactions[transaction.user_id].append(transaction.id)
        
        # Update balance
        if transaction.type in [TransactionType.CREDIT, TransactionType.PURCHASE, TransactionType.BONUS, TransactionType.SUBSCRIPTION]:
            self.user_balances[transaction.user_id] = transaction.balance_after
        elif transaction.type == TransactionType.DEBIT:
            self.user_balances[transaction.user_id] = transaction.balance_after

    def purchase_credits(self, user_id: str, package_id: str, payment_id: str, payment_method: str) -> Transaction:
        """Process credit purchase"""
        package = self.get_package_by_id(package_id)
        if not package:
            raise ValueError(f"Invalid package: {package_id}")
        
        # Check tier requirement
        if package.tier_requirement:
            user_tier = self._get_user_tier(user_id)
            if user_tier != package.tier_requirement:
                raise ValueError(f"Package requires {package.tier_requirement.value} tier")
        
        total_credits = package.credits + package.bonus_credits
        
        metadata = {
            "package_id": package_id,
            "package_name": package.name,
            "payment_id": payment_id,
            "payment_method": payment_method,
            "price_usd": package.price_usd,
            "base_credits": package.credits,
            "bonus_credits": package.bonus_credits
        }
        
        return self.credit_user(
            user_id=user_id,
            amount=total_credits,
            description=f"Purchased {package.name}",
            transaction_type=TransactionType.PURCHASE,
            metadata=metadata
        )

    def initialize_user_balance(self, user_id: str, tier: Tier = Tier.FREE) -> int:
        """Initialize user balance based on tier"""
        tier_config = self.tier_configs[tier]
        initial_credits = tier_config["initial_credits"]
        
        self.user_balances[user_id] = initial_credits
        
        # Record initial transaction
        transaction = Transaction(
            id=str(uuid.uuid4()),
            user_id=user_id,
            type=TransactionType.BONUS,
            amount=initial_credits,
            description=f"Initial credits for {tier.value} tier",
            timestamp=datetime.utcnow(),
            balance_after=initial_credits,
            tier_at_time=tier.value,
            metadata={"tier": tier.value, "initial": True}
        )
        
        self._add_transaction(transaction)
        return initial_credits

    def get_user_transactions(self, user_id: str, limit: int = 50, offset: int = 0, transaction_type: Optional[TransactionType] = None) -> List[Transaction]:
        """Get user's transaction history with filtering"""
        transaction_ids = self.user_transactions.get(user_id, [])
        
        # Filter by transaction type
        if transaction_type:
            filtered_ids = []
            for tid in transaction_ids:
                if tid in self.transactions and self.transactions[tid].type == transaction_type:
                    filtered_ids.append(tid)
            transaction_ids = filtered_ids
        
        # Sort by timestamp (newest first)
        transaction_ids.sort(key=lambda tid: self.transactions[tid].timestamp, reverse=True)
        
        # Apply pagination
        paginated_ids = transaction_ids[offset:offset + limit]
        
        return [self.transactions[tid] for tid in paginated_ids]

    def get_transaction_stats(self, user_id: str, days: int = 30) -> Dict[str, Any]:
        """Get user's transaction statistics"""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        user_txns = self.get_user_transactions(user_id, limit=10000)
        
        recent_txns = [t for t in user_txns if t.timestamp >= cutoff_date]
        
        total_credits = sum(t.amount for t in recent_txns if t.type in [TransactionType.CREDIT, TransactionType.PURCHASE, TransactionType.BONUS, TransactionType.SUBSCRIPTION])
        total_debits = sum(t.amount for t in recent_txns if t.type == TransactionType.DEBIT)
        
        transactions_by_type = {}
        for txn in recent_txns:
            txn_type = txn.type.value
            if txn_type not in transactions_by_type:
                transactions_by_type[txn_type] = {"count": 0, "total": 0}
            
            transactions_by_type[txn_type]["count"] += 1
            transactions_by_type[txn_type]["total"] += txn.amount
        
        # Request type breakdown
        requests_by_type = {}
        for txn in recent_txns:
            if txn.request_type:
                req_type = txn.request_type
                if req_type not in requests_by_type:
                    requests_by_type[req_type] = {"count": 0, "credits": 0}
                
                requests_by_type[req_type]["count"] += 1
                requests_by_type[req_type]["credits"] += txn.amount
        
        return {
            "period_days": days,
            "total_transactions": len(recent_txns),
            "total_credits_earned": total_credits,
            "total_credits_spent": total_debits,
            "net_credits": total_credits - total_debits,
            "transactions_by_type": transactions_by_type,
            "requests_by_type": requests_by_type,
            "current_balance": self.get_user_balance(user_id),
            "average_daily_spending": total_debits / days if days > 0 else 0
        }

    def record_usage(self, user_id: str, request_type: str, complexity: RequestComplexity, credits_used: int, tier: str, model_used: str, processing_time: float, success: bool, error_message: Optional[str] = None):
        """Record credit usage for analytics"""
        usage = CreditUsage(
            user_id=user_id,
            date=datetime.utcnow(),
            request_type=request_type,
            complexity=complexity,
            credits_used=credits_used,
            tier=tier,
            model_used=model_used,
            processing_time=processing_time,
            success=success,
            error_message=error_message
        )
        
        if user_id not in self.usage_history:
            self.usage_history[user_id] = []
        
        self.usage_history[user_id].append(usage)
        
        # Keep only last 1000 records per user
        if len(self.usage_history[user_id]) > 1000:
            self.usage_history[user_id] = self.usage_history[user_id][-1000:]

    def get_usage_analytics(self, user_id: str, days: int = 30) -> Dict[str, Any]:
        """Get usage analytics for a user"""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        user_usage = self.usage_history.get(user_id, [])
        
        recent_usage = [u for u in user_usage if u.date >= cutoff_date]
        
        if not recent_usage:
            return {
                "period_days": days,
                "total_requests": 0,
                "total_credits_used": 0,
                "success_rate": 0.0,
                "average_processing_time": 0.0,
                "requests_by_type": {},
                "requests_by_complexity": {},
                "models_usage": {}
            }
        
        total_requests = len(recent_usage)
        successful_requests = len([u for u in recent_usage if u.success])
        total_credits_used = sum(u.credits_used for u in recent_usage)
        total_processing_time = sum(u.processing_time for u in recent_usage)
        
        requests_by_type = {}
        requests_by_complexity = {}
        models_usage = {}
        
        for usage in recent_usage:
            # By type
            req_type = usage.request_type
            if req_type not in requests_by_type:
                requests_by_type[req_type] = {"count": 0, "credits": 0}
            requests_by_type[req_type]["count"] += 1
            requests_by_type[req_type]["credits"] += usage.credits_used
            
            # By complexity
            complexity = usage.complexity.value
            if complexity not in requests_by_complexity:
                requests_by_complexity[complexity] = {"count": 0, "credits": 0}
            requests_by_complexity[complexity]["count"] += 1
            requests_by_complexity[complexity]["credits"] += usage.credits_used
            
            # By model
            model = usage.model_used
            if model not in models_usage:
                models_usage[model] = {"count": 0, "credits": 0}
            models_usage[model]["count"] += 1
            models_usage[model]["credits"] += usage.credits_used
        
        return {
            "period_days": days,
            "total_requests": total_requests,
            "total_credits_used": total_credits_used,
            "success_rate": successful_requests / total_requests if total_requests > 0 else 0.0,
            "average_processing_time": total_processing_time / total_requests if total_requests > 0 else 0.0,
            "requests_by_type": requests_by_type,
            "requests_by_complexity": requests_by_complexity,
            "models_usage": models_usage
        }

    def _get_user_tier(self, user_id: str) -> str:
        """Get user's current tier (simplified)"""
        # In a real implementation, this would check user's subscription
        return "free"  # Default to free tier

    def get_package_by_id(self, package_id: str) -> Optional[CreditPackage]:
        """Get credit package by ID"""
        return next((p for p in self.credit_packages if p.id == package_id), None)

    def get_packages(self, tier: Optional[Tier] = None) -> List[CreditPackage]:
        """Get available credit packages, optionally filtered by tier"""
        if tier:
            return [p for p in self.credit_packages if not p.tier_requirement or p.tier_requirement == tier]
        return self.credit_packages

    def get_subscription_plans(self) -> List[SubscriptionPlan]:
        """Get available subscription plans"""
        return [p for p in self.subscription_plans if p.is_active]

    def get_plan_by_id(self, plan_id: str) -> Optional[SubscriptionPlan]:
        """Get subscription plan by ID"""
        return next((p for p in self.subscription_plans if p.id == plan_id), None)

    def get_system_stats(self) -> Dict[str, Any]:
        """Get system-wide credit statistics"""
        total_users = len(self.user_balances)
        total_transactions = len(self.transactions)
        total_credits_in_circulation = sum(self.user_balances.values())
        
        # Transaction breakdown
        txn_counts = {}
        for txn in self.transactions.values():
            txn_type = txn.type.value
            txn_counts[txn_type] = txn_counts.get(txn_type, 0) + 1
        
        return {
            "total_users": total_users,
            "total_transactions": total_transactions,
            "total_credits_in_circulation": total_credits_in_circulation,
            "transaction_breakdown": txn_counts,
            "active_packages": len([p for p in self.credit_packages if not p.expires_at or p.expires_at > datetime.utcnow()]),
            "active_plans": len([p for p in self.subscription_plans if p.is_active])
        }

# Global credit manager instance
credit_manager = EnhancedCreditManager()
