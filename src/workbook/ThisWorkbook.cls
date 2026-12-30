VERSION 1.0 CLASS
BEGIN
  MultiUse = -1
END
Attribute VB_Name = "ThisWorkbook"
Attribute VB_PredeclaredId = True
Option Explicit
' Invalidate results whenever inputs are edited; do not change Excel globals.
Private Sub Workbook_SheetChange(ByVal Sh As Object, ByVal Target As Range)
    Select Case Sh.Name
        Case "Params", "Counterparties", "NettingSets", "SingleNameHedges", "IndexHedges", "IndexConstituents"
            M_Main.ClearOutputs
    End Select
End Sub

' Hide the Cover's macro notice while macros run; show it in every saved file (#247).
Private Sub Workbook_Open()
    M_Main.ShowCoverNotice False
End Sub

Private Sub Workbook_BeforeSave(ByVal SaveAsUI As Boolean, Cancel As Boolean)
    M_Main.ShowCoverNotice True
End Sub

Private Sub Workbook_AfterSave(ByVal Success As Boolean)
    M_Main.ShowCoverNotice False
End Sub
