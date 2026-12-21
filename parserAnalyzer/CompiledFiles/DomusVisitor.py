# Generated from Domus.g4 by ANTLR 4.9.2
from antlr4 import *
if __name__ is not None and "." in __name__:
    from .DomusParser import DomusParser
else:
    from DomusParser import DomusParser

# This class defines a complete generic visitor for a parse tree produced by DomusParser.

class DomusVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by DomusParser#program.
    def visitProgram(self, ctx:DomusParser.ProgramContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#sentence.
    def visitSentence(self, ctx:DomusParser.SentenceContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#declareStmt.
    def visitDeclareStmt(self, ctx:DomusParser.DeclareStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#qualifier.
    def visitQualifier(self, ctx:DomusParser.QualifierContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#idList.
    def visitIdList(self, ctx:DomusParser.IdListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#mutateStmt.
    def visitMutateStmt(self, ctx:DomusParser.MutateStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#actionVerb.
    def visitActionVerb(self, ctx:DomusParser.ActionVerbContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#ruleStmt.
    def visitRuleStmt(self, ctx:DomusParser.RuleStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#queryRoomStatus.
    def visitQueryRoomStatus(self, ctx:DomusParser.QueryRoomStatusContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#queryDeviceValue.
    def visitQueryDeviceValue(self, ctx:DomusParser.QueryDeviceValueContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#unitTarget.
    def visitUnitTarget(self, ctx:DomusParser.UnitTargetContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#showStmt.
    def visitShowStmt(self, ctx:DomusParser.ShowStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#compExpr.
    def visitCompExpr(self, ctx:DomusParser.CompExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#singleTerm.
    def visitSingleTerm(self, ctx:DomusParser.SingleTermContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#singleAtom.
    def visitSingleAtom(self, ctx:DomusParser.SingleAtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#arithExpr.
    def visitArithExpr(self, ctx:DomusParser.ArithExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#tempAtom.
    def visitTempAtom(self, ctx:DomusParser.TempAtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#timeAtom.
    def visitTimeAtom(self, ctx:DomusParser.TimeAtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#boolAtom.
    def visitBoolAtom(self, ctx:DomusParser.BoolAtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#deviceRefAtom.
    def visitDeviceRefAtom(self, ctx:DomusParser.DeviceRefAtomContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#stateLit.
    def visitStateLit(self, ctx:DomusParser.StateLitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#entityName.
    def visitEntityName(self, ctx:DomusParser.EntityNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#contextualWord.
    def visitContextualWord(self, ctx:DomusParser.ContextualWordContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#compOp.
    def visitCompOp(self, ctx:DomusParser.CompOpContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by DomusParser#arithOp.
    def visitArithOp(self, ctx:DomusParser.ArithOpContext):
        return self.visitChildren(ctx)



del DomusParser