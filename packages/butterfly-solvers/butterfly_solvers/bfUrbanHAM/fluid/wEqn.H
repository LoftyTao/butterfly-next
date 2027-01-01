{
    dimensionedScalar Dm("Dm",dimensionSet(0,2,-1,0,0,0,0),scalar(2.5e-5));
    scalar Sct = 0.7;

    humidityDatum datum(w, runTime.timeIndex() == 1);
    const tmp<volScalarField> moistureSource = gra.Sw() + veg.Sq();
    auto transport = [&](volScalarField& x)
    {
        return
        (
            fvm::ddt(rho, x)
          + fvm::div(phi, x)
          - fvm::laplacian(rho*Dm + rho*turb.nut()/Sct, x)
         ==
            moistureSource() + fvModels.source(rho, x)
        );
    };

    if (datum.active()) datum.balance(transport(w)(), phi);
    fvScalarMatrix wEqn(transport(datum.field()));
    wEqn.relax();

    fvConstraints.constrain(wEqn);
    wEqn.solve();

    // When transpiration switches off, the new steady problem can have a
    // spatially constant solution. Test it against the complete unrelaxed
    // equation, including patch terms, after recording the actual solve.
    // Accept only an exact zero in every cell, on every rank.
    if
    (
        datum.active()
     && gMax(mag(moistureSource().primitiveField())) == 0
     && gMax(mag(datum.field().primitiveField())) > 0
    )
    {
        volScalarField& deltaW = datum.field();
        const scalarField solved(deltaW.primitiveField());
        deltaW.primitiveFieldRef() = scalar(0);
        deltaW.correctBoundaryConditions();
        const tmp<volScalarField> test = transport(deltaW)() & deltaW;
        if (gMax(mag(test().primitiveField())) != 0)
        {
            deltaW.primitiveFieldRef() = solved;
            deltaW.correctBoundaryConditions();
        }
        else
        {
            Info<< "w: uniform inlet solution satisfies the source-free "
                << "steady equation exactly" << nl;
        }
    }

    datum.restore();
    fvConstraints.constrain(w);
}
