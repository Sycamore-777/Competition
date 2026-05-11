import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import type { ActionRecommendation } from "@/types/task";
import { RECOMMENDATION_CONFIG } from "@/constants";

interface ActionCardProps {
  recommendation: ActionRecommendation;
}

export function ActionCard({ recommendation }: ActionCardProps) {
  const config =
    RECOMMENDATION_CONFIG[recommendation.recommendation_type] ??
    RECOMMENDATION_CONFIG.manual_review;

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="text-base">处置建议</CardTitle>
          <Badge className={`${config.bgColor} ${config.color} border-0`}>
            {config.label}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <p className="text-sm text-muted-foreground mb-1">置信度</p>
          <div className="flex items-center gap-3">
            <Progress value={recommendation.confidence * 100} className="flex-1" />
            <span className="text-sm font-medium w-12 text-right">
              {(recommendation.confidence * 100).toFixed(0)}%
            </span>
          </div>
        </div>

        <div>
          <p className="text-sm text-muted-foreground mb-1">建议理由</p>
          <p className="text-sm">{recommendation.reasoning}</p>
        </div>

        {recommendation.matched_rules.length > 0 && (
          <>
            <Separator />
            <div>
              <p className="text-sm text-muted-foreground mb-2">命中规则</p>
              <div className="space-y-2">
                {recommendation.matched_rules.map((rule) => (
                  <div
                    key={rule.rule_id}
                    className="flex items-center gap-3 text-sm rounded-lg border p-3"
                  >
                    <Badge variant="outline" className="shrink-0">
                      {rule.rule_id}
                    </Badge>
                    <div className="flex-1 min-w-0">
                      <p className="font-medium">{rule.rule_name}</p>
                      <p className="text-xs text-muted-foreground">
                        条件: {rule.condition} | 阈值: {rule.threshold} | 实际:{" "}
                        {rule.actual}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {recommendation.multi_agent_eval && (
          <>
            <Separator />
            <div>
              <p className="text-sm text-muted-foreground mb-2">多智能体评估</p>
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg border p-3">
                  <p className="text-xs text-muted-foreground">风险评估</p>
                  <p className="text-sm font-medium">
                    等级: {recommendation.multi_agent_eval.risk_assessment.level} |{" "}
                    得分: {recommendation.multi_agent_eval.risk_assessment.score}
                  </p>
                </div>
                <div className="rounded-lg border p-3">
                  <p className="text-xs text-muted-foreground">约束核查</p>
                  <p className="text-sm font-medium">
                    {recommendation.multi_agent_eval.constraint_check.pass
                      ? "通过"
                      : "不通过"}{" "}
                    | 燃料: {recommendation.multi_agent_eval.constraint_check.fuel_remaining}
                  </p>
                </div>
                <div className="rounded-lg border p-3">
                  <p className="text-xs text-muted-foreground">策略匹配</p>
                  <p className="text-sm font-medium">
                    {recommendation.multi_agent_eval.strategy_match.strategy} |{" "}
                    优先级: {recommendation.multi_agent_eval.strategy_match.priority}
                  </p>
                </div>
                <div className="rounded-lg border p-3">
                  <p className="text-xs text-muted-foreground">共识决策</p>
                  <p className="text-sm font-medium">
                    一致性: {(recommendation.multi_agent_eval.consensus.agreement * 100).toFixed(0)}%
                  </p>
                </div>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
